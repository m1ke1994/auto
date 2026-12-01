"""Bounded, offline image replacement for versioned Studio source archives."""
import base64
import binascii
import hashlib
import io
import re
from html import escape
from html.parser import HTMLParser
from pathlib import PurePosixPath

MAX_IMAGE_BYTES = 900_000
MAX_IMAGE_PIXELS = 12_000_000
MAX_IMAGES = 100
TRUSTED = {"CinemaModel.vue", "SceneStory.vue", "SceneCarousel.vue", "HeroObjectStage.vue", "AboutMetrics.vue"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCKED = {"script", "style", "svg", "math", "pre", "code", "picture"}
SOURCE_KEYS = {"src", ":src", "v-bind:src"}
# Tokenize the entire opening tag, not a regex search inside quoted attribute values.
ATTRIBUTE = re.compile(r'''\s+([^\s=<>/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s<>"'=]+)))?''')


def attribute_spans(opening):
    start = re.match(r"<img\b", opening, re.I)
    if not start:
        return None
    pos, attrs = start.end(), {}
    while True:
        if re.fullmatch(r"\s*/?>", opening[pos:]):
            return attrs
        match = ATTRIBUTE.match(opening, pos)
        if not match:
            return None
        key = match.group(1).lower()
        if key in attrs:
            return None
        attrs[key] = (match.start(), match.end())
        pos = match.end()


class Images(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.offsets = [0] + [m.end() for m in re.finditer("\n", source)]
        self.stack = []
        self.images = []
        self.feed(source)
        self.close()

    def image(self, attrs):
        if not self.stack or not self.stack[-1][1] or self.stack[-1][2]:
            return
        pairs = dict(attrs)
        if len(pairs) != len(attrs) or any(k in pairs for k in ("v-bind", "v-for", "v-pre", "v-html", "srcset", ":srcset", "v-bind:srcset", ":alt", "v-bind:alt")):
            return
        keys = SOURCE_KEYS.intersection(pairs)
        if len(keys) != 1:
            return
        key = next(iter(keys))
        value = pairs[key]
        if not isinstance(value, str) or not value.strip() or len(value) > 250:
            return
        if key != "src" and not (re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", value) or re.fullmatch(r"\./tn-editor-media/[0-9a-f]{64}\.webp", value)):
            return
        if key == "src" and not (value.startswith(("./", "../", "/")) and not value.startswith("//")):
            return
        alt = pairs.get("alt") or ""
        if len(alt) > 500 or "{{" in alt:
            return
        opening = self.get_starttag_text()
        spans = attribute_spans(opening)
        if spans is None or key not in spans or set(spans) != set(pairs):
            return
        row, col = self.getpos()
        start = self.offsets[row-1] + col
        self.images.append({"start":start,"end":start+len(opening),"opening":opening,"spans":spans,"key":key,"source":value,"alt":alt,"section":self.stack[-1][3] or "content"})

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.image(attrs)
        if tag in VOID:
            return
        parent = self.stack[-1] if self.stack else ("",False,False,"")
        pairs = dict(attrs)
        blocked = parent[2] or tag in BLOCKED or any(k in pairs for k in ("v-for", "v-pre", "v-html", "v-slot")) or any(k.startswith(("v-slot:", "#")) for k in pairs)
        section = pairs.get("data-tn-section") or (tag if tag in ("header", "footer") else parent[3])
        self.stack.append((tag, tag == "template" or parent[1], blocked, section))

    def handle_startendtag(self, tag, attrs):
        if tag == "img":
            self.image(attrs)

    def handle_endtag(self, tag):
        for index in range(len(self.stack)-1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break


def image_catalog(files):
    result = []
    for name, value in sorted(files.items()):
        if not name.startswith("src/") or not name.endswith(".vue") or PurePosixPath(name).name in TRUSTED or len(value) > 64000:
            continue
        for item in Images(value.decode("utf-8")).images:
            item["file"] = name
            item["id"] = hashlib.sha256(f'{name}:{item["start"]}:{item["opening"]}'.encode()).hexdigest()[:32]
            match = re.fullmatch(r"src/pages/([a-z][a-z0-9-]{0,31})\.vue", name)
            item["page"] = match.group(1) if match else "home" if name == "src/App.vue" else "shared"
            result.append(item)
            if len(result) >= MAX_IMAGES:
                return result
    return result


def dynamic_image_catalog(files):
    """Find literal image entries in small Vue data arrays used by galleries.

    Gallery components receive ``item.image`` rather than a literal ``img
    src``.  The editor must expose the object entry, not the shared component
    implementation, so replacing one collection item cannot alter the 3D
    model or every gallery using the same renderer.
    """
    result=[]
    imported={}
    for name,value in sorted(files.items()):
        if not name.startswith("src/") or not name.endswith(".vue") or len(value)>64000:
            continue
        source=value.decode("utf-8")
        for match in re.finditer(r"import\s+([A-Za-z_$][A-Za-z0-9_$]*)\s+from\s+(['\"])\./media/([^'\"]+)\2",source):
            imported[match.group(1)]=("src/media/"+match.group(3),name)
        for array in re.finditer(r"const\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*\[([\s\S]{0,48000}?)\n\s*\]",source):
            array_name=array.group(1).lower()
            section="services" if (array_name.startswith("collection") or any(word in array_name for word in ("gallery","portfolio"))) else "benefits" if ("story" in array_name or "chapter" in array_name) else "content"
            body_start=array.start(2)
            for item in re.finditer(r"\{([^{}]{0,12000})\}",array.group(2)):
                body=item.group(1)
                image=re.search(r"\bimage\s*:\s*([A-Za-z_$][A-Za-z0-9_$]*)",body)
                if not image or image.group(1) not in imported:
                    continue
                alt=re.search(r"\balt\s*:\s*(['\"])(.*?)\1",body,re.S)
                item_start=body_start+item.start(1)
                image_start=body_start+item.start(1)+image.start(1)
                image_end=body_start+item.start(1)+image.end(1)
                alt_start=alt_end=None
                if alt:
                    alt_start=body_start+item.start(1)+alt.start(2)
                    alt_end=body_start+item.start(1)+alt.end(2)
                path=imported[image.group(1)][0]
                page_match=re.fullmatch(r"src/pages/([a-z][a-z0-9-]{0,31})\.vue",name)
                entry={"file":name,"start":image_start,"end":image_end,"source":path,
                       "variable":image.group(1),"section":section,"alt":alt.group(2) if alt else "",
                       "page":page_match.group(1) if page_match else "home" if name=="src/App.vue" else "shared",
                       "dynamic":True,"alt_start":alt_start,"alt_end":alt_end}
                entry["id"]=hashlib.sha256(f'{name}:{image_start}:{image_end}:{image.group(1)}'.encode()).hexdigest()[:32]
                result.append(entry)
                if len(result)>=MAX_IMAGES:
                    return result
    return result


def public_images(files):
    items=image_catalog(files)+dynamic_image_catalog(files)
    return [{key:item.get(key, "") for key in ("id", "alt", "section", "page", "source")} for item in items[:MAX_IMAGES]]


def sanitize_image(encoded):
    if not isinstance(encoded, str) or not 1 <= len(encoded) <= (MAX_IMAGE_BYTES // 3) * 4:
        raise ValueError("Image payload exceeds limit")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid image encoding") from exc
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds limit")
    from PIL import Image, ImageOps
    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in ("JPEG", "PNG", "WEBP") or getattr(source, "n_frames", 1) != 1:
                raise ValueError("Only single-frame JPEG, PNG and WebP are supported")
            width, height = source.size
            if min(width, height) < 16 or max(width, height) > 4096 or width * height > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions exceed limits")
            image = ImageOps.exif_transpose(source)
            image = image.convert("RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB")
            image.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
            for quality in (84, 72, 60):
                output = io.BytesIO()
                image.save(output, format="WEBP", quality=quality, method=4)
                data = output.getvalue()
                if len(data) <= MAX_IMAGE_BYTES:
                    return data
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Invalid image data") from exc
    raise ValueError("Optimized image exceeds limit")


def replace_image(files, change):
    if not isinstance(change, dict) or set(change) != {"id", "text", "image_b64"}:
        raise ValueError("Invalid image change")
    all_images=image_catalog(files)+dynamic_image_catalog(files)
    target = next((item for item in all_images if item["id"] == change["id"]), None)
    alt = change["text"]
    if not target or not isinstance(alt, str) or not 2 <= len(alt.strip()) <= 500 or any(c in "{}" or ord(c) < 32 or ord(c) == 127 for c in alt):
        raise ValueError("Invalid image field or alternative text")
    data = sanitize_image(change["image_b64"])
    digest=hashlib.sha256(data).hexdigest()
    filename = "tn-editor-media/" + digest + ".webp"
    path = "public/" + filename
    if target.get("dynamic"):
        path="src/media/tn-editor-"+digest+".webp"
    replacements = []
    if target.get("dynamic"):
        source=files[target["file"]].decode("utf-8")
        replacements=[(target["start"],target["end"],"tnEditorMedia"+digest[:12])]
        if target.get("alt_start") is not None:
            replacements.append((target["alt_start"],target["alt_end"],escape(alt.strip(),quote=True)))
        else:
            raise ValueError("Gallery image is missing a literal alt field")
        last_import=max((m.end() for m in re.finditer(r"^import\s+[^\n]+",source,re.M)),default=0)
        import_line="\nimport tnEditorMedia"+digest[:12]+" from './media/tn-editor-"+digest+".webp'"
        replacements.append((last_import,last_import,import_line))
        edited=source
        for left,right,value in sorted(replacements,reverse=True):
            edited=edited[:left]+value+edited[right:]
    else:
        opening = target["opening"]
        start, end = target["spans"][target["key"]]
        replacements.append((start, end, ' :src="\'./' + filename + '\'"'))
        alt_attr = ' alt="' + escape(alt.strip(), quote=True) + '"'
        if "alt" in target["spans"]:
            start, end = target["spans"]["alt"]
            replacements.append((start, end, alt_attr))
        else:
            end = re.search(r"\s*/?>$", opening).start()
            replacements.append((end, end, alt_attr))
        source = files[target["file"]].decode("utf-8")
        for start, end, value in sorted(replacements, reverse=True):
            opening = opening[:start] + value + opening[end:]
        edited = source[:target["start"]] + opening + source[target["end"]:]
    edited = edited.encode("utf-8")
    if len(edited) > 64000:
        raise ValueError("Edited component exceeds limit")
    result = {**files, target["file"]:edited, path:data}
    if len(result) > 180 or sum(map(len, result.values())) > 40 * 1024 * 1024:
        raise ValueError("Edited archive exceeds limit")
    return result
