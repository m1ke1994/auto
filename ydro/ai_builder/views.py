import io
import json
import logging
import shutil
import zipfile
from .manual_edit import read_source, fingerprint, public_fields, apply_changes, ManualEditError
from .section_catalog import available_sections, valid_scope
from .page_catalog import validate_pages, verify_built_pages, read_built_page_plan
from .site_planner import plan_site
from pathlib import Path
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Project, Revision, BlockEdit, ProjectVersion
from .block_jobs import BLOCKS, state as edit_state, block_edit_data, active_for_owner, queue_edit, run_dist
from .design import STYLES, preview, source_files
from .jobs import RUN_NAME, job_root, output_root, project_dist, queue_project, refresh_project, visual_result, progress_event
from .provider import generate, mode, GenerationError
from .worker_health import worker_health
from .versions import archive_for, ensure_history, history_data, verify_version, record as record_version

logger = logging.getLogger(__name__)


def _cleanup_project_artifacts(job_ids, run_names):
    """Remove only artifacts owned exclusively by a deleted Studio project."""
    jobs = job_root()
    for job_id in job_ids:
        for folder, pattern in (
            ("pending", f"{job_id}.json*"),
            ("running", f"{job_id}.json*"),
            ("status", f"{job_id}.json*"),
            ("logs", f"{job_id}.log*"),
        ):
            directory = jobs / folder
            if not directory.is_dir():
                continue
            for path in directory.glob(pattern):
                try:
                    if path.is_file() or path.is_symlink():
                        path.unlink()
                except OSError:
                    logger.exception("Could not remove Studio job artifact %s", path)
        result = jobs / "running" / f"{job_id}.result.txt"
        try:
            if result.is_file() or result.is_symlink():
                result.unlink()
        except OSError:
            logger.exception("Could not remove Studio job result %s", result)

    try:
        root = output_root().resolve()
    except (OSError, RuntimeError):
        logger.exception("Could not resolve Studio output root during project cleanup")
        return
    for name in sorted(run_names):
        if not isinstance(name, str) or not RUN_NAME.fullmatch(name):
            continue
        target = root / name
        try:
            if target.is_symlink():
                target.unlink()
                continue
            resolved = target.resolve()
            if resolved.parent != root or not target.exists():
                continue
            if target.is_dir():
                shutil.rmtree(target)
            elif target.is_file():
                target.unlink()
        except (OSError, RuntimeError):
            logger.exception("Could not remove Studio run directory %s", target)


def _job_run_name(job_id):
    """Read the worker's preserved run name even when candidate validation failed."""
    path = job_root() / "status" / f"{job_id}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return ""
    if not isinstance(data, dict) or data.get("project_id") != str(job_id):
        return ""
    name = data.get("run_directory", "")
    return name if isinstance(name, str) and RUN_NAME.fullmatch(name) else ""


def _project_run_names(project, edits):
    names = {project.run_directory, _job_run_name(project.pk)}
    names.update(project.versions.values_list("run_directory", flat=True))
    for edit in edits:
        names.add(edit.base_run)
        names.add(_job_run_name(edit.pk))
    return {name for name in names if isinstance(name, str) and RUN_NAME.fullmatch(name)}


def _shared_project_run_names(project, run_names):
    if not run_names:
        return set()
    other_projects = Project.objects.exclude(pk=project.pk).only("id", "run_directory")
    shared = set(other_projects.filter(run_directory__in=run_names).values_list("run_directory", flat=True))
    for other in other_projects:
        candidate = _job_run_name(other.pk)
        if candidate in run_names:
            shared.add(candidate)
    shared.update(ProjectVersion.objects.exclude(project_id=project.pk).filter(
        run_directory__in=run_names).values_list("run_directory", flat=True))
    other_edits = BlockEdit.objects.exclude(project_id=project.pk).only("id", "base_run")
    shared.update(other_edits.filter(base_run__in=run_names).values_list("base_run", flat=True))
    for edit in other_edits:
        candidate = _job_run_name(edit.pk)
        if candidate in run_names:
            shared.add(candidate)
    return shared


class ContactInput(serializers.Serializer):
    phone=serializers.RegexField(r"^\+?[0-9 ()-]{5,32}$",required=False,allow_blank=True,max_length=32)
    email=serializers.EmailField(required=False,allow_blank=True,max_length=180)
    address=serializers.CharField(required=False,allow_blank=True,max_length=250)
    yandex_map=serializers.CharField(required=False,allow_blank=True,max_length=1000)
    telegram=serializers.URLField(required=False,allow_blank=True,max_length=250)
    vk=serializers.URLField(required=False,allow_blank=True,max_length=250)
    whatsapp=serializers.URLField(required=False,allow_blank=True,max_length=250)
    website=serializers.URLField(required=False,allow_blank=True,max_length=250)

    def validate(self, attrs):
        from urllib.parse import urlsplit
        import re
        attrs={k:v for k,v in attrs.items() if v}
        for key,value in attrs.items():
            if any(ord(c)<32 or ord(c)==127 for c in value):
                raise serializers.ValidationError({key:"Недопустимый символ."})
        if attrs.get("email") and not re.fullmatch(r"[^\s@<>\x22\x27:;,?&#%]+@[^\s@<>\x22\x27:;,?&#%]+\.[^\s@<>\x22\x27:;,?&#%]+",attrs["email"]):
            raise serializers.ValidationError({"email":"Укажите обычный публичный email."})
        phone=attrs.get("phone","")
        if phone and not 5<=sum(c.isdigit() for c in phone)<=15:
            raise serializers.ValidationError({"phone":"Укажите действительный формат номера."})
        for key in ("telegram","vk","whatsapp","website"):
            if key in attrs:
                url=urlsplit(attrs[key])
                if url.scheme not in ("http","https") or not url.hostname or url.username or url.password or "\\" in attrs[key] or any(c.isspace() for c in attrs[key]):
                    raise serializers.ValidationError({key:"Укажите публичную ссылку http:// или https://."})
        if attrs.get("yandex_map"):
            value=attrs["yandex_map"]
            try:
                url=urlsplit(value)
                valid=(url.scheme=="https" and url.netloc in ("api-maps.yandex.ru","yandex.ru") and ((url.netloc=="api-maps.yandex.ru" and re.fullmatch(r"/frame/v1/-/[A-Za-z0-9_-]+/?",url.path)) or (url.netloc=="yandex.ru" and url.path=="/map-widget/v1/")) and not url.fragment and not any(c.isspace() or c in "\\<>\"\'" for c in value))
            except ValueError:
                valid=False
            if not valid or not attrs.get("address"):
                raise serializers.ValidationError({"yandex_map":"Укажите адрес и HTTPS-ссылку src официального виджета Яндекс Карт."})
        return attrs

class PageInput(serializers.Serializer):
    slug=serializers.CharField(max_length=32)
    title=serializers.CharField(max_length=80)

class ProjectInput(serializers.Serializer):
    name=serializers.CharField(max_length=120)
    prompt=serializers.CharField(max_length=8000)
    contacts=ContactInput(required=False,default=dict)
    style=serializers.ChoiceField(choices=STYLES,default="auto")
    engine=serializers.ChoiceField(choices=("quick","cinematic"),default="cinematic")
    asset_style=serializers.ChoiceField(choices=("realistic","stylized"),default="realistic",write_only=True)
    hero_mode=serializers.ChoiceField(choices=("auto","immersive","product","split","cinematic","editorial","environment"),default="auto",write_only=True)
    require_model=serializers.BooleanField(default=False,write_only=True)
    pages=PageInput(many=True,max_length=5,required=False,default=list)
    # Legacy clients sent only ``pages``; infer their mode while new clients
    # use this explicit value as the single source of truth.
    site_type=serializers.ChoiceField(choices=("landing","multipage"),required=False,allow_null=True,default=None)

    def validate(self, attrs):
        try:
            attrs["pages"]=validate_pages(attrs["pages"])
        except ValueError as exc:
            raise serializers.ValidationError({"pages":str(exc)}) from exc
        if attrs["site_type"] is None:
            attrs["site_type"] = "multipage" if attrs["pages"] else "landing"
        if attrs["site_type"] == "landing" and attrs["pages"]:
            raise serializers.ValidationError({"pages":"Landing page не может содержать отдельные маршруты."})
        if attrs["pages"] and attrs["engine"]!="cinematic":
            raise serializers.ValidationError({"pages":"Многостраничный режим доступен для полноценного сайта."})
        return attrs

class EditInput(serializers.Serializer):
    instruction=serializers.CharField(max_length=8000)
    revision=serializers.IntegerField(required=False,min_value=1)

def revision_data(r):
    return {"id":r.id,"instruction":r.instruction,"html":r.html,"created_at":r.created_at,"provider":r.provider,"design":bool(r.design)}

def project_data(p,detail=False):
    p=refresh_project(p)
    dist=project_dist(p)
    data={
        "id":str(p.id),"name":p.name,"prompt":p.prompt,"style":p.style, "contacts":p.contacts,
        "created_at":p.created_at,"updated_at":p.updated_at,
        "published_revision":p.published_revision_id,"mode":mode(),"engine":p.engine,
        "generation_status":p.generation_status,"generation_stage":p.generation_stage,
        "site_type":p.site_type,"pages":p.pages,
        "generation_error":p.generation_error,
        "generation_event_at":progress_event(p),
        "preview_path":f"/studio-preview/{p.preview_token}/" if dist else "",
        "visual_review":visual_result(p,dist),
        "source_archive_available":bool(dist and (dist.parent/"tracknode-agent-site.zip").is_file()),
        "preview_version":p.run_directory,
        "block_edit":block_edit_data(latest) if (latest:=p.block_edits.first()) else None,
    }
    if detail:
        data["revisions"]=[revision_data(r) for r in p.revisions.all()[:30]]
        data["block_edits"]=[block_edit_data(e) for e in p.block_edits.all()[:30]]
        data["versions"]=history_data(p)
    return data

class StudioView(APIView):
    permission_classes=[IsAuthenticated]
    def initial(self,*args,**kwargs):
        if not getattr(settings,"STUDIO_DEMO_ENABLED",False):
            raise Http404
        super().initial(*args,**kwargs)
    def project(self,request,pk):
        return get_object_or_404(Project,pk=pk,owner=request.user)

class Config(StudioView):
    def get(self,request):
        provider=mode()
        configured=provider=="demo" or (provider in ("yandex","deepseek") and bool(settings.STUDIO_AI_KEY and settings.STUDIO_AI_MODEL and (provider!="yandex" or settings.STUDIO_AI_FOLDER)))
        return Response({
            "provider":provider,"configured":configured,"styles":STYLES,
            "cinematic_enabled":bool(getattr(settings,"STUDIO_CINEMATIC_ENABLED",False)),
            "worker":worker_health(),
            "cinematic_max_cost_usd":float(getattr(settings,"STUDIO_CINEMATIC_MAX_COST_USD",2.50)),
        })

class Projects(StudioView):
    def get(self,request):
        return Response([project_data(p) for p in Project.objects.filter(owner=request.user)[:100]])
    def post(self,request):
        s=ProjectInput(data=request.data)
        s.is_valid(raise_exception=True)
        if Project.objects.filter(owner=request.user).count()>=20:
            return Response({"detail":"Локальный лимит: 20 проектов."},status=400)
        values=dict(s.validated_data)
        asset_style=values.pop("asset_style")
        hero_mode=values.pop("hero_mode")
        require_model=values.pop("require_model")
        engine=values["engine"]
        if engine=="cinematic":
            if values["site_type"] == "landing":
                values["pages"] = []
            elif not values["pages"]:
                values["pages"] = plan_site(values["name"], values["prompt"], values["site_type"])
            if not getattr(settings,"STUDIO_CINEMATIC_ENABLED",False):
                return Response({"detail":"Кинематографический движок не запущен локально."},status=503)
            health=worker_health()
            if not health["available"]:
                return Response({"detail":"Обработчик Studio недоступен. Новое задание не создано."},status=503)
            if values["pages"] and not health["multipage_available"]:
                return Response({"detail":"Многостраничный режим требует обновления Worker и образов генератора."},status=503)
            with transaction.atomic():
                get_user_model().objects.select_for_update().get(pk=request.user.pk)
                for active in Project.objects.filter(owner=request.user,engine="cinematic",generation_status__in=("queued","running")):
                    refresh_project(active)
                if active_for_owner(request.user) or Project.objects.filter(owner=request.user,engine="cinematic",generation_status__in=("queued","running")).exists():
                    return Response({"detail":"Дождитесь завершения текущей кинематографической генерации. Платные параллельные повторы отключены."},status=409)
                profile="cinema" if values["style"] in ("auto","cinema","3d") else ("premium" if values["style"]=="premium" else "standard")
                with transaction.atomic():
                    p=Project.objects.create(owner=request.user,generation_status="queued",generation_stage="queued",**values)
                    transaction.on_commit(lambda: queue_project(p,profile=profile,asset_style=asset_style,hero_mode=hero_mode,require_model=require_model))
                return Response(project_data(p,True),status=202)
        values.pop("engine",None)
        values.pop("pages",None)
        # site_type is persisted on Project, but the legacy deterministic
        # quick generator only accepts name/prompt/style/instruction fields.
        values.pop("site_type",None)
        contacts=values.pop("contacts",{})
        if contacts:
            return Response({"detail":"Контактная группа доступна в Cinematic Engine."},status=400)
        try:
            spec=generate(**values)
        except GenerationError as exc:
            return Response({"detail":str(exc)},status=502)
        with transaction.atomic():
            p=Project.objects.create(owner=request.user,engine="quick",**values)
            Revision.objects.create(project=p,instruction=p.prompt,html=preview(spec),design=spec,provider=mode())
        return Response(project_data(p,True),status=201)

class Detail(StudioView):
    def get(self,request,pk):
        return Response(project_data(self.project(request,pk),True))

    @transaction.atomic
    def delete(self,request,pk):
        project=get_object_or_404(Project.objects.select_for_update(),pk=pk,owner=request.user)
        project=refresh_project(project)
        edits=list(project.block_edits.all())
        job_ids=[str(project.pk),*(str(edit.pk) for edit in edits)]
        jobs=job_root()
        active=[]
        for job_id in job_ids:
            for folder in ("pending","running"):
                path=jobs/folder/f"{job_id}.json"
                if path.exists() or path.is_symlink():
                    active.append(path)
        if active:
            return Response(
                {"detail":"Нельзя удалить проект, пока выполняется генерация или правка. Дождитесь завершения задания."},
                status=409,
            )

        run_names=_project_run_names(project,edits)
        shared=_shared_project_run_names(project,run_names)
        removable_runs=tuple(sorted(run_names-shared))
        transaction.on_commit(
            lambda ids=tuple(job_ids), runs=removable_runs: _cleanup_project_artifacts(ids,runs)
        )
        project.delete()
        return Response(status=204)

class Edit(StudioView):
    def post(self,request,pk):
        p=self.project(request,pk)
        if p.engine=="cinematic":
            return Response({"detail":"Для кинематографического проекта создайте новое контролируемое задание; автоматические платные repair-циклы отключены."},status=400)
        s=EditInput(data=request.data)
        s.is_valid(raise_exception=True)
        if p.revisions.count()>=30:
            return Response({"detail":"Локальный лимит: 30 версий."},status=400)
        latest=p.revisions.first()
        base=get_object_or_404(p.revisions,pk=s.validated_data["revision"]) if "revision" in s.validated_data else latest
        instruction=s.validated_data["instruction"]
        try:
            spec=generate(p.name,p.prompt,p.style,instruction,base.design if base and base.design else None)
        except GenerationError as exc:
            return Response({"detail":str(exc)},status=502)
        with transaction.atomic():
            p=get_object_or_404(Project.objects.select_for_update(),pk=pk,owner=request.user)
            if p.revisions.count()>=30 or p.revisions.first().id!=latest.id:
                return Response({"detail":"Проект уже изменён. Откройте его заново."},status=409)
            Revision.objects.create(project=p,instruction=instruction,html=preview(spec),design=spec,provider=mode())
        return Response(project_data(p,True))

class Publish(StudioView):
    @transaction.atomic
    def post(self,request,pk,revision):
        p=get_object_or_404(Project.objects.select_for_update(),pk=pk,owner=request.user)
        if p.engine=="cinematic":
            return Response({"detail":"Кинематографический результат уже сохранён локально и не публикуется автоматически."},status=400)
        p.published_revision=get_object_or_404(p.revisions,pk=revision)
        p.save(update_fields=["published_revision"])
        return Response(project_data(p,True))

class Export(StudioView):
    def get(self,request,pk,revision):
        p=self.project(request,pk)
        r=get_object_or_404(p.revisions,pk=revision)
        output=io.BytesIO()
        with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as z:
            files=source_files(r.design) if r.design else {"index.html":r.html,"README.txt":"Legacy static demo."}
            for path,content in files.items():
                z.writestr(path,content)
        response=HttpResponse(output.getvalue(),content_type="application/zip")
        response["Content-Disposition"]='attachment; filename="tracknode-site.zip"'
        return response

class CinematicExport(StudioView):
    def get(self,request,pk):
        p=refresh_project(self.project(request,pk))
        dist=project_dist(p)
        archive=(Path(settings.STUDIO_OUTPUT_ROOT)/p.run_directory/"tracknode-agent-site.zip") if dist else None
        if not archive or not archive.is_file():
            raise Http404
        response=FileResponse(archive.open("rb"),content_type="application/zip")
        response["Content-Disposition"]='attachment; filename="tracknode-cinematic-site.zip"'
        return response

class HeroOptions(serializers.Serializer):
    direction=serializers.ChoiceField(("auto","large-static","large-dynamic","compact-product","organic","abstract","human-scale","universal"),required=False)
    motion=serializers.ChoiceField(("directed","still"),required=False)
    speed=serializers.ChoiceField(("focused","balanced","calm"),required=False)
    lighting=serializers.ChoiceField(("auto","softbox","dramatic"),required=False)
    captions=serializers.ListField(child=serializers.CharField(min_length=2,max_length=145),min_length=1,max_length=5,required=False)

    def validate_captions(self, captions):
        if len(set(captions))!=len(captions) or any("{" in text for text in captions):
            raise serializers.ValidationError("Use distinct plain-text captions.")
        return captions


class BlockInput(serializers.Serializer):
    instruction=serializers.CharField(max_length=4000)
    expected_version=serializers.UUIDField()
    upgrade_motion=serializers.BooleanField(default=False)
    local_hero_film=serializers.BooleanField(default=False)
    hero_options=HeroOptions(required=False)

class Blocks(StudioView):
    @transaction.atomic
    def get(self,request,pk):
        p=refresh_project(get_object_or_404(Project.objects.select_for_update(),pk=pk,owner=request.user))
        dist=project_dist(p)
        if not dist:
            return Response({"available":False,"blocks":[],"expected_version":None})
        history=history_data(p)
        version=next((v for v in history if v["current"]),None)
        try:
            sections=available_sections(dist.parent/"tracknode-agent-site.zip")
        except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile,RuntimeError,NotImplementedError):
            sections={}
        labels={**BLOCKS,"teachers":"Преподаватели","reviews":"Отзывы","pricing":"Стоимость",
                "faq":"Вопросы и ответы","blog":"Блог","schedule":"Расписание","subjects":"Предметы",
                "results":"Результаты","gallery":"Галерея","portfolio":"Портфолио","team":"Команда"}
        # A scope is only offered if the existing source parser has proved
        # that it is unique and editable. Page grouping is presentation metadata.
        pages={page["slug"]:page["title"] for page in p.pages}
        blocks=[]
        for key,(source,_,_) in sections.items():
            slug=next((slug for slug in pages if source == "src/pages/"+slug+".vue"),None)
            page="shared" if key in ("header","footer") else slug or "home"
            label=pages[slug] if slug and key=="page-"+slug else labels.get(key,key.replace("-"," ").capitalize())
            blocks.append({"id":key,"label":label,"page":page})
        return Response({"available":bool(sections and version),"expected_version":version["id"] if version else None,
                         "blocks":blocks})

class RegenerateBlock(StudioView):
    @transaction.atomic
    def post(self,request,pk,block):
        # Serialize requests for this owner/project. One outstanding edit at a time.
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        p=refresh_project(get_object_or_404(Project.objects.select_for_update(),pk=pk,owner=request.user))
        if not getattr(settings,"STUDIO_CINEMATIC_ENABLED",False):
            return Response({"detail":"Cinematic Engine недоступен."},status=503)
        health=worker_health()
        if not health["scope_edit_available"] or (p.pages and not health["multipage_available"]):
            return Response({"detail":"Обработчик ИИ-редактора недоступен или требует обновления."},status=503)
        if not valid_scope(block):
            raise Http404
        dist=project_dist(p)
        if not dist or not (dist.parent/"tracknode-agent-site.zip").is_file():
            return Response({"detail":"Для правки необходим исходный ZIP готового Cinema-сайта."},status=400)
        for active in Project.objects.filter(owner=request.user,engine="cinematic",generation_status__in=("queued","running")):
            refresh_project(active)
        if active_for_owner(request.user) or Project.objects.filter(owner=request.user,engine="cinematic",generation_status__in=("queued","running")).exists():
            return Response({"detail":"Дождитесь завершения активного задания."},status=409)
        if any(edit_state(e)["status"]=="complete" for e in p.block_edits.filter(decision="pending")):
            return Response({"detail":"Сначала примите или отклоните готовый вариант блока."},status=409)
        if p.block_edits.count()>=30:
            return Response({"detail":"Локальный лимит: 30 правок проекта."},status=400)
        s=BlockInput(data=request.data)
        s.is_valid(raise_exception=True)
        active=ensure_history(p)
        if not active or active.id != s.validated_data["expected_version"]:
            return Response({"detail":"Версия сайта изменилась. Выберите раздел заново."},status=409)
        if not verify_version(active):
            return Response({"detail":"Исходная сборка недоступна или изменена."},status=409)
        try:
            scopes=available_sections(archive_for(active))
        except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile,RuntimeError,NotImplementedError):
            scopes={}
        if block not in scopes:
            return Response({"detail":"Раздел отсутствует, неоднозначен или защищён от редактирования."},status=400)
        local_film=s.validated_data["local_hero_film"]
        if local_film and block!="home":
            return Response({"detail":"Полноэкранная сцена доступна только для Hero."},status=400)
        edit=BlockEdit.objects.create(project=p,block=block,base_run=p.run_directory,base_stage=p.generation_stage,
            instruction="Full-screen two-act Hero film (local, no AI)" if local_film else s.validated_data["instruction"],upgrade_motion=block=="home" and (local_film or s.validated_data["upgrade_motion"]))
        transaction.on_commit(lambda:queue_edit(edit,local_hero_film=local_film,hero_options=s.validated_data.get("hero_options"),source_sha256=active.manifest["archive_sha256"]))
        return Response(project_data(p,True),status=202)

class BlockDecision(StudioView):
    @transaction.atomic
    def post(self,request,pk,edit_id,action):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        p=get_object_or_404(Project.objects.select_for_update(),pk=pk,owner=request.user)
        e=get_object_or_404(p.block_edits.select_for_update(),pk=edit_id)
        s=edit_state(e)
        if s["status"]!="complete":
            return Response({"detail":"Вариант ещё не прошёл техническую проверку."},status=409)
        if action=="accept" and e.decision=="pending" and p.run_directory==e.base_run:
            if not verify_built_pages(run_dist(s["run_directory"]),p.pages):
                return Response({"detail":"В новой версии отсутствуют заявленные страницы."},status=409)
            ensure_history(p)
            p.run_directory=s["run_directory"]
            p.generation_stage="technical-preview"
            e.decision="accepted"
        elif action=="discard" and e.decision=="pending":
            e.decision="discarded"
        elif action=="rollback" and e.decision=="accepted" and p.run_directory==s["run_directory"] and run_dist(e.base_run):
            if active_for_owner(request.user) or any(edit_state(x)["status"]=="complete" for x in p.block_edits.filter(decision="pending")):
                return Response({"detail":"Сначала завершите, примите или отклоните текущую правку."},status=409)
            ensure_history(p)
            previous=p.versions.filter(run_directory=e.base_run).first()
            if not previous or not verify_version(previous):
                return Response({"detail":"Исходная сборка недоступна или её файлы изменены."},status=409)
            previous_pages=read_built_page_plan(run_dist(e.base_run))
            if previous_pages is None:
                return Response({"detail":"Структура предыдущей версии недоступна."},status=409)
            p.pages=previous_pages
            p.site_type="multipage" if previous_pages else "landing"
            p.run_directory=e.base_run
            p.generation_stage=e.base_stage
            e.decision="rolled_back"
        else:
            return Response({"detail":"Версия уже изменена или действие недоступно."},status=409)
        p.save(update_fields=["run_directory","generation_stage","pages","site_type","updated_at"])
        e.save(update_fields=["decision"])
        if action=="accept":
            record_version(p,kind="accepted",instruction=e.instruction,edit=e)
        elif action=="rollback":
            previous=p.versions.filter(run_directory=e.base_run).first()
            record_version(p,kind="restored",restored_from=previous)
        return Response(project_data(p,True))


class RestoreVersionInput(serializers.Serializer):
    expected_version = serializers.UUIDField()


class ProjectVersions(StudioView):
    def get(self, request, pk):
        return Response(history_data(refresh_project(self.project(request, pk))))


class VersionRestore(StudioView):
    @transaction.atomic
    def post(self, request, pk, version_id):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        p = get_object_or_404(Project.objects.select_for_update(), pk=pk, owner=request.user)
        if p.engine != "cinematic" or p.generation_status != "complete":
            return Response({"detail": "Восстановление доступно для готового сайта."}, status=409)
        data = RestoreVersionInput(data=request.data)
        data.is_valid(raise_exception=True)
        active = ensure_history(p)
        target = get_object_or_404(p.versions, pk=version_id)
        if not active or active.id != data.validated_data["expected_version"]:
            return Response({"detail": "Версия сайта уже изменилась. Обновите проект."}, status=409)
        if target.id == active.id:
            return Response(project_data(p, True))
        for pending in Project.objects.filter(owner=request.user, engine="cinematic",
                                               generation_status__in=("queued", "running")):
            refresh_project(pending)
        if (active_for_owner(request.user)
                or Project.objects.filter(owner=request.user, engine="cinematic",
                                          generation_status__in=("queued", "running")).exists()
                or any(edit_state(e)["status"] == "complete"
                       for e in p.block_edits.filter(decision="pending"))):
            return Response({"detail": "Сначала завершите, примите или отклоните активную правку."}, status=409)
        target_pages=read_built_page_plan(run_dist(target.run_directory))
        if target_pages is None or not verify_version(target):
            return Response({"detail": "Сборка или архив версии недоступны либо не прошли проверку целостности."}, status=409)
        p.run_directory = target.run_directory
        p.generation_stage = target.generation_stage
        p.pages = target_pages
        p.site_type = "multipage" if target_pages else "landing"
        p.save(update_fields=["run_directory", "generation_stage", "pages", "site_type", "updated_at"])
        record_version(p, kind="restored", restored_from=target)
        return Response(project_data(p, True))


class VersionExport(StudioView):
    def get(self, request, pk, version_id):
        p = self.project(request, pk)
        version = get_object_or_404(p.versions, pk=version_id)
        archive = archive_for(version)
        if not archive:
            raise Http404
        if not verify_version(version):
            return Response({"detail": "Файлы версии изменены. Экспорт остановлен."}, status=409)
        response = FileResponse(archive.open("rb"), content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="tracknode-version-{version.number}.zip"'
        return response


class ManualChangeInput(serializers.Serializer):
    id = serializers.RegexField(r"^[0-9a-f]{32}$")
    text = serializers.CharField(min_length=2, max_length=500)
    styles = serializers.DictField(child=serializers.CharField(max_length=16), required=False)
    image_b64 = serializers.CharField(max_length=1_200_000, required=False, trim_whitespace=False, write_only=True)

    def validate(self, attrs):
        if 'image_b64' in attrs and 'styles' in attrs:
            raise serializers.ValidationError('Image and style changes must be separate.')
        return attrs


class StructureInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=("add","up","down","delete"))
    section_id = serializers.RegexField(r"^[a-z][a-z0-9-]{0,47}$")
    title = serializers.CharField(min_length=2,max_length=120,required=False)
    body = serializers.CharField(min_length=10,max_length=1200,required=False)


class ManualEditInput(serializers.Serializer):
    expected_version = serializers.UUIDField()
    source_fingerprint = serializers.RegexField(r"^[0-9a-f]{64}$")
    changes = ManualChangeInput(many=True, min_length=1, max_length=12, required=False)
    structure = StructureInput(required=False)

    def validate(self, attrs):
        if ("changes" in attrs)==("structure" in attrs):
            raise serializers.ValidationError("Provide either visual changes or one structure operation.")
        if "structure" in attrs:
            attrs["changes"]=[{"structure":attrs.pop("structure")}]
        return attrs


class VisualFields(StudioView):
    def get(self, request, pk):
        p = refresh_project(self.project(request, pk))
        dist = project_dist(p)
        if not dist:
            return Response({"detail": "Откройте готовый Cinema-сайт."}, status=409)
        history = history_data(p)
        version = next((v for v in history if v["current"]), None)
        if not version:
            return Response({"detail": "Версия сайта недоступна."}, status=409)
        try:
            files = read_source(dist.parent / "tracknode-agent-site.zip")
            fields = public_fields(files)
            from .editor_media import public_images
            images = public_images(files)
            from .editor_structure import structure_catalog
            structure = structure_catalog(files)
        except (OSError, ValueError, UnicodeError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
            return Response({"detail": "Исходники недоступны для ручного редактирования."}, status=409)
        from .manual_edit import STYLE_CHOICES, COLOR_PROPERTIES
        return Response({"expected_version": version["id"], "source_fingerprint": fingerprint(files),
                         "fields": fields, "images": images, "structure": structure, "style_choices": {k: sorted(v) for k,v in STYLE_CHOICES.items()},
                         "color_properties": sorted(COLOR_PROPERTIES)})


class VisualSave(StudioView):
    @transaction.atomic
    def post(self, request, pk):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        p = refresh_project(get_object_or_404(Project.objects.select_for_update(), pk=pk, owner=request.user))
        health=worker_health()
        if not getattr(settings, "STUDIO_CINEMATIC_ENABLED", False) or not health["visual_available"] or (p.pages and not health["multipage_available"]):
            return Response({"detail": "Обработчик визуального редактора недоступен или требует обновления. Черновик не отправлен."}, status=503)
        data = ManualEditInput(data=request.data)
        data.is_valid(raise_exception=True)
        payload = data.validated_data
        image_edit=any("image_b64" in c for c in payload["changes"])
        structure_edit=payload["changes"][0].get("structure")
        if image_edit and len(payload["changes"]) != 1:
            return Response({"detail":"Заменяйте одно изображение за одну правку."}, status=400)
        if any('styles' in c for c in payload['changes']) and not worker_health()['visual_style_available']:
            return Response({'detail':'Обновите обработчик визуального редактора.'}, status=503)
        active = ensure_history(p)
        if not active or active.id != payload["expected_version"]:
            return Response({"detail": "Версия сайта изменилась. Откройте редактор заново."}, status=409)
        for pending in Project.objects.filter(owner=request.user, engine="cinematic",
                                               generation_status__in=("queued", "running")):
            refresh_project(pending)
        if (active_for_owner(request.user)
                or Project.objects.filter(owner=request.user, engine="cinematic",
                                          generation_status__in=("queued", "running")).exists()
                or any(edit_state(e)["status"] == "complete" for e in p.block_edits.filter(decision="pending"))):
            return Response({"detail": "Завершите или отклоните текущее задание."}, status=409)
        if p.block_edits.count() >= 30:
            return Response({"detail": "Локальный лимит: 30 правок проекта."}, status=400)
        if not verify_version(active):
            return Response({"detail": "Исходная сборка недоступна или изменена."}, status=409)
        try:
            files = read_source(archive_for(active))
            apply_changes(files, payload["source_fingerprint"], payload["changes"])
        except (OSError, ValueError, UnicodeError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
            message = "Изображение или исходная версия не прошли проверку. Выберите JPEG, PNG или WebP и проверьте описание." if image_edit else "Текст или исходная версия не прошли проверку. Используйте обычный текст и обновите редактор."
            if structure_edit:
                message="Раздел защищён, связан с другими элементами или операция недоступна для этой версии."
            return Response({"detail": message}, status=400)
        instruction="Замена изображения (без ИИ)" if image_edit else "Ручное редактирование (без ИИ)"
        if structure_edit:
            label={"add":"Добавление","up":"Перемещение вверх","down":"Перемещение вниз","delete":"Удаление"}[structure_edit["action"]]
            instruction=f"{label} раздела {structure_edit['section_id']} (без ИИ)"
        edit = BlockEdit.objects.create(project=p, block="manual", base_run=p.run_directory,
                                       base_stage=p.generation_stage,instruction=instruction)
        transaction.on_commit(lambda: queue_edit(edit, manual=payload))
        return Response(project_data(p, True), status=202)
