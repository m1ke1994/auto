"""Bounded AI site-structure planner with a deterministic safe fallback."""
import json
import re
import time
import requests
from django.conf import settings
from .page_catalog import validate_pages

MAX_PLAN_ATTEMPTS = 2
SLUG = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
RESERVED = {"index", "home", "assets", "api", "admin", "tn-pages-contract"}
SYSTEM = """Return only JSON {\"pages\":[{\"title\":\"...\",\"slug\":\"...\",\"purpose\":\"...\"}]}.
Plan a website structure from the brief. Exclude home: trusted code adds it automatically.
Landing returns an empty pages array. Multipage returns 1-5 additional pages. Preserve explicitly
named pages and order; do not add generic pages when the user named pages. Slugs are lowercase
ASCII letters/digits/hyphens, 1-32 chars, never paths, extensions, queries or reserved names.
Titles and purposes are plain text."""

def _fallback(prompt, site_type):
    if site_type == "landing": return []
    text = prompt.casefold()
    explicit = re.search(r"(?:страниц(?:ы|а)|pages?)\s*[:\-]\s*([^\n.;]+)", prompt, re.I)
    if explicit:
        rows=[]
        aliases={"главная":"home","номера":"rooms","ресторан":"restaurant","контакты":"contacts","услуги":"services","команда":"team","портфолио":"portfolio","о компании":"about","spa":"spa"}
        for raw in re.split(r",|;|\s+и\s+|\s+and\s+", explicit.group(1)):
            title=raw.strip(" \t\"'«»()")
            slug=aliases.get(title.casefold(),re.sub(r"[^a-z0-9]+","-",title.casefold()).strip("-")[:32])
            if slug == "home": continue
            if len(title)>=2 and SLUG.fullmatch(slug) and slug not in RESERVED and slug not in {x["slug"] for x in rows}:
                rows.append({"title":title[:80],"slug":slug})
        if rows: return rows[:5]
    if any(x in text for x in ("отел", "hotel", "spa", "курорт")):
        return [{"title":"Номера","slug":"rooms"},{"title":"Ресторан","slug":"restaurant"},{"title":"SPA","slug":"spa"},{"title":"Контакты","slug":"contacts"}]
    if any(x in text for x in ("юрид", "адвокат", "law", "legal")):
        return [{"title":"Услуги","slug":"services"},{"title":"Команда","slug":"team"},{"title":"Практика","slug":"practice"},{"title":"Контакты","slug":"contacts"}]
    if any(x in text for x in ("строител", "стройк", "construction", "архитект")):
        return [{"title":"Услуги","slug":"services"},{"title":"Портфолио","slug":"portfolio"},{"title":"О компании","slug":"about"},{"title":"Контакты","slug":"contacts"}]
    return [{"title":"О компании","slug":"about"},{"title":"Услуги","slug":"services"},{"title":"Контакты","slug":"contacts"}]

def _validate(raw, site_type):
    if site_type == "landing": return []
    if not isinstance(raw, dict) or not isinstance(raw.get("pages"), list): raise ValueError("Invalid planner JSON")
    rows=[]
    for item in raw["pages"][:5]:
        if not isinstance(item, dict) or not isinstance(item.get("title"), str) or not isinstance(item.get("slug"), str): raise ValueError("Invalid planner page")
        rows.append({"slug":item["slug"],"title":item["title"]})
    return validate_pages(rows)

def plan_site(name, prompt, site_type):
    if site_type == "landing": return []
    provider=getattr(settings,"STUDIO_AI_PROVIDER","demo"); key=getattr(settings,"STUDIO_AI_KEY",""); model=getattr(settings,"STUDIO_AI_MODEL","")
    if provider not in ("deepseek", "yandex") or not key or not model: return _fallback(prompt, site_type)
    if provider == "deepseek": url="https://api.deepseek.com/chat/completions"; headers={"Authorization":"Bearer "+key}
    else:
        folder=getattr(settings,"STUDIO_AI_FOLDER","")
        if not folder: return _fallback(prompt, site_type)
        url="https://ai.api.cloud.yandex.net/v1/chat/completions"; headers={"Authorization":"Api-Key "+key,"OpenAI-Project":folder}; model=f"gpt://{folder}/{model}" if not model.startswith("gpt://") else model
    payload={"model":model,"messages":[{"role":"system","content":SYSTEM},{"role":"user","content":json.dumps({"name":name,"brief":prompt,"site_type":site_type},ensure_ascii=False)}],"max_tokens":1000}
    if provider == "deepseek": payload.update(thinking={"type":"disabled"},response_format={"type":"json_object"})
    for attempt in range(MAX_PLAN_ATTEMPTS):
        try:
            response=requests.post(url,headers=headers,json=payload,timeout=(8,45),allow_redirects=False)
            if response.status_code in (408,425,429,500,502,503,504) and attempt+1<MAX_PLAN_ATTEMPTS: time.sleep(2); continue
            response.raise_for_status(); content=response.json()["choices"][0]["message"]["content"].strip().strip("`")
            return _validate(json.loads(content),site_type)
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            if attempt+1 == MAX_PLAN_ATTEMPTS: break
    return _fallback(prompt, site_type)
