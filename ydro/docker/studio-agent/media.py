"""Bounded Pexels photo retrieval. No user-supplied download URLs or secret output."""
import io
import json
import re
import time
from urllib.parse import urlsplit
import requests
from PIL import Image, ImageOps

MAX_SEARCHES = 5
MAX_PHOTOS = 12
MAX_DOWNLOAD = 12 * 1024 * 1024
MAX_OUTPUT = 2 * 1024 * 1024

def allowed_url(value, hosts):
    if not isinstance(value,str):
        return False
    try:
        u = urlsplit(value)
        return (u.scheme == "https" and u.netloc.lower() in hosts
                and not u.username and not u.password and bool(u.path))
    except ValueError:
        return False

def short_text(value, limit=200):
    return value.strip()[:limit] if isinstance(value,str) else ""

class MediaLibrary:
    def __init__(self, key):
        self._key = key.strip()
        self.searches = 0
        self.downloads = 0
        self.candidates = {}
        self.assets = {}
        self.credits = {}

    @property
    def enabled(self):
        return bool(self._key)

    def search(self, query, orientation="landscape"):
        if not self.enabled:
            raise ValueError("Pexels is not configured. Use procedural illustrations.")
        if not 3 <= len(query.strip()) <= 160 or orientation not in ("landscape","portrait","square"):
            raise ValueError("Use a 3-160 character photo query and landscape, portrait or square.")
        if self.searches >= MAX_SEARCHES:
            raise ValueError("Photo search limit reached.")
        self.searches += 1
        try:
            with requests.get("https://api.pexels.com/v1/search",
                headers={"Authorization":self._key},
                params={"query":query.strip(),"orientation":orientation,"per_page":12},
                timeout=(8,20),allow_redirects=False,stream=True) as response:
                if response.status_code != 200:
                    raise ValueError("Pexels search HTTP " + str(response.status_code))
                data = json.loads(self._bounded_bytes(response,256*1024))
            result = []
            for photo in data.get("photos",[])[:12]:
                pid = photo.get("id")
                if type(pid) is not int or not 0 < pid < 10**15:
                    continue
                src = photo.get("src",{}).get("large2x")
                page = photo.get("url")
                if not allowed_url(src,{"images.pexels.com"}) or not allowed_url(page,{"www.pexels.com","pexels.com"}):
                    continue
                self.candidates[pid] = {"id":pid,"photographer":short_text(photo.get("photographer"),120),
                    "alt":short_text(photo.get("alt")),"url":page,"download":src,
                    "width":photo.get("width"),"height":photo.get("height")}
                result.append({k:v for k,v in self.candidates[pid].items() if k != "download"})
            return result
        except (requests.RequestException, KeyError, TypeError, AttributeError, json.JSONDecodeError):
            raise ValueError("Pexels search failed; check connectivity or quota.") from None

    @staticmethod
    def _bounded_bytes(response,limit):
        buf=bytearray()
        for chunk in response.iter_content(64*1024):
            if len(buf)+len(chunk)>limit:
                raise ValueError("Pexels response exceeds size limit.")
            buf.extend(chunk)
        return bytes(buf)

    def save(self, photo_id):
        if type(photo_id) is not int or photo_id not in self.candidates:
            raise ValueError("Choose a photo id from the current Pexels search.")
        path=f"src/media/pexels-{photo_id}.webp"
        if path in self.assets:
            return self.credits[path]
        if self.downloads >= MAX_PHOTOS:
            raise ValueError("Photo download limit reached.")
        item=self.candidates[photo_id]
        try:
            # No API key on CDN requests; no redirects, only a vetted CDN URL.
            with requests.get(item["download"],timeout=(8,30),allow_redirects=False,stream=True) as response:
                if response.status_code != 200:
                    raise ValueError("Pexels image HTTP "+str(response.status_code))
                raw=self._bounded_bytes(response,MAX_DOWNLOAD)
            with Image.open(io.BytesIO(raw)) as source:
                if source.format not in ("JPEG","PNG","WEBP") or source.width*source.height>25_000_000:
                    raise ValueError("Unsupported or oversized photo.")
                image=ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((1920,1920),Image.Resampling.LANCZOS)
                out=io.BytesIO()
                image.save(out,"WEBP",quality=82,method=4)
                data=out.getvalue()
            if not data or len(data)>MAX_OUTPUT:
                raise ValueError("Optimized photo exceeds size limit.")
        except (requests.RequestException,OSError,Image.DecompressionBombError):
            raise ValueError("Pexels image download or decoding failed.") from None
        credit={"path":path,"id":photo_id,"photographer":item["photographer"],
                "alt":item["alt"],"url":item["url"],"width":image.width,"height":image.height}
        self.assets[path]=data
        self.credits[path]=credit
        self.downloads=len(self.credits)
        return credit

    def replace(self, path, photo_id):
        """Replace one existing credited photo without increasing the active asset count."""
        if not isinstance(path,str) or not re.fullmatch(r"src/media/pexels-[0-9]{1,15}\.webp",path):
            raise ValueError("Choose an exact existing local Pexels asset path.")
        if path not in self.assets or path not in self.credits:
            raise ValueError("The photo to replace is not present in this project.")
        if type(photo_id) is not int or photo_id not in self.candidates:
            raise ValueError("Choose a replacement photo id from the current Pexels search.")
        new_path=f"src/media/pexels-{photo_id}.webp"
        if new_path==path:
            return self.credits[path]
        old_asset=self.assets.pop(path)
        old_credit=self.credits.pop(path)
        self.downloads=len(self.credits)
        try:
            return self.save(photo_id)
        except Exception:
            self.assets[path]=old_asset
            self.credits[path]=old_credit
            self.downloads=len(self.credits)
            raise


def photo_queries(subject):
    """Bounded topic searches; stock imagery illustrates a subject, not a specific client product."""
    subject=" ".join(str(subject).split())[:110]
    if not subject:
        return []
    if re.search(r"\b(?:sports car|supercar|automobile|car|coupe|roadster|vehicle)\b",subject,re.I):
        return ["sports car exterior automotive photography", "sports car interior steering wheel", "sports car headlight wheel detail"]
    cleaned=re.sub(r"\b(?:isolated|realistic|photorealistic|premium|3d|model)\b","",subject,flags=re.I)
    cleaned=" ".join(cleaned.split()).strip(" ,.-") or subject
    return [cleaned, (cleaned+" detail")[:160], (cleaned+" editorial photography")[:160]]


def prepare_editorial_photos(library, subject, *, target=9, budget_seconds=60):
    """Prefetch before the LLM writes code; no LLM calls.
    Keep provider bounds, credits, and deduplication. Failed search/download
    is a visible warning rather than a generation crash.
    """
    if not library.enabled:
        print("PHOTO_PREFLIGHT_UNAVAILABLE: Pexels key missing",flush=True)
        return list(library.credits.values())
    queries=photo_queries(subject)
    if not queries:
        return list(library.credits.values())
    target=max(0,min(MAX_PHOTOS,int(target)))
    deadline=time.monotonic()+budget_seconds
    attempted=set()
    failures=0
    for query in queries:
        if len(library.credits)>=target or time.monotonic()>=deadline or failures>=3:
            break
        print("PHOTO_PREFLIGHT_SEARCH: "+query,flush=True)
        try:
            candidates=library.search(query)
        except ValueError as exc:
            print("PHOTO_PREFLIGHT_WARNING: "+str(exc),flush=True)
            failures+=1
            continue
        words=set(re.findall(r"[a-z]{3,}",query.lower()))-{"photography","editorial","detail","exterior"}
        def rank(photo):
            alt=str(photo.get("alt","")).lower()
            terms=set(re.findall(r"[a-z]{3,}",alt))
            width=photo.get("width")
            return (len(words&terms),bool(alt),type(width) is int and width>=900)
        candidates=sorted(candidates,key=rank,reverse=True)
        saved=0
        for photo in candidates:
            if len(library.credits)>=target or saved>=3 or failures>=3 or time.monotonic()>=deadline:
                break
            pid=photo["id"]
            if pid in attempted or f"src/media/pexels-{pid}.webp" in library.credits:
                continue
            if queries[0].startswith("sports car") and not re.search(r"\b(?:car|cars|automotive|vehicle|vehicles|supercar|coupe|porsche|ferrari|lamborghini|mustang|bmw|mercedes|audi|corvette|mclaren|steering|headlight)\b",str(photo.get("alt","")),re.I):
                continue
            attempted.add(pid)
            try:
                asset=library.save(pid)
                saved+=1
                print("PHOTO_PREFLIGHT_SAVED: "+asset["path"],flush=True)
            except ValueError as exc:
                failures+=1
                print("PHOTO_PREFLIGHT_WARNING: "+str(exc),flush=True)
    print(f"PHOTO_PREFLIGHT_READY: {len(library.credits)} credited photographs; requested={target}",flush=True)
    return list(library.credits.values())


def referenced_photos(credits, files):
    """Count distinct credited photo filenames referenced by Vue/JS/CSS.
    This is a source contract, not proof of actual rendering or aesthetic quality.
    """
    source="\n".join(v for k,v in files.items() if k.endswith((".vue",".js",".ts",".css")))
    names=set(re.findall(r"(?<![A-Za-z0-9_-])pexels-[0-9]{1,15}\.webp(?![A-Za-z0-9_.-])",source))
    return {path for path in credits if path.rsplit("/",1)[-1] in names}
