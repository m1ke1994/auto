"""Versioned declarative input; no generated source code or network URLs."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Key = Annotated[str, Field(pattern=r'^[a-z][a-z0-9-]{0,63}$')]
Text = Annotated[str, Field(min_length=1, max_length=4000)]
Color = Annotated[str, Field(pattern=r'^#[0-9a-fA-F]{6}$')]
Route = Annotated[str, Field(pattern=r'^/(?:[a-z0-9-]+(?:/[a-z0-9-]+)*)?$')]
MediaKind = Literal['image', 'video', 'model3d']
Mode = Literal['auto', 'photo', 'video', '3d', 'hybrid']
Requirement = Literal['required', 'optional', 'disabled']


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)


class Intent(Contract):
    site_type: Literal['landing', 'multipage'] | None = None
    media_mode: Mode = 'auto'
    explicit_3d: bool = False
    explicit_video: bool = False
    animation: bool = True


class Policy(Contract):
    site_type: Literal['landing', 'multipage']
    model3d: Requirement
    video: Requirement
    motion: Requirement


def resolve_defaults(intent: Intent) -> Policy:
    """Explicit settings override defaults; contradictions never silently degrade."""
    mode = intent.media_mode
    if intent.explicit_3d and mode in ('photo', 'video'):
        raise ValueError('explicit 3D conflicts with selected media mode')
    if intent.explicit_video and mode in ('photo', '3d'):
        raise ValueError('explicit video conflicts with selected media mode')
    return Policy(
        site_type=intent.site_type or 'landing',
        model3d='required' if intent.explicit_3d or mode == '3d' else (
            'optional' if mode == 'hybrid' else 'disabled'),
        video='required' if intent.explicit_video or mode == 'video' else (
            'optional' if mode in ('auto', 'hybrid') else 'disabled'),
        motion='optional' if intent.animation else 'disabled',
    )


class Design(Contract):
    background: Color = '#F4F1EB'
    foreground: Color = '#171717'
    accent: Color = '#806848'
    typography: Literal['sans', 'serif', 'editorial', 'mono'] = 'sans'
    density: Literal['compact', 'balanced', 'spacious'] = 'balanced'
    corners: Literal['square', 'soft', 'round'] = 'soft'


class Asset(Contract):
    id: Key
    kind: MediaKind
    description: Text
    required: bool = True


class Scene(Contract):
    placement: Literal['center-background', 'inline', 'split'] = 'center-background'
    camera: Literal['product', 'architecture', 'automotive'] = 'product'
    rotation_degrees: int = Field(default=360, ge=0, le=720)
    zoom: float = Field(default=1.0, ge=0.5, le=2.0, allow_inf_nan=False)


class Block(Contract):
    id: Key
    kind: Literal['stack', 'grid', 'split', 'bento', 'text', 'media', 'faq', 'lead-form', 'scene3d']
    title: Text | None = None
    text: Text | None = None
    asset_id: Key | None = None
    scene: Scene | None = None
    motion: Literal['none', 'fade', 'fade-up'] = 'none'
    children: list['Block'] = Field(default_factory=list, max_length=24)

    @model_validator(mode='after')
    def shape(self):
        container = self.kind in ('stack', 'grid', 'split', 'bento')
        if container != bool(self.children):
            raise ValueError('only composition blocks have children; they cannot be empty')
        if (self.kind in ('media', 'scene3d')) != bool(self.asset_id):
            raise ValueError('media and scene3d require an asset; other blocks cannot reference one')
        if (self.kind == 'scene3d') != (self.scene is not None):
            raise ValueError('scene configuration belongs only to scene3d')
        if self.kind in ('text', 'faq', 'lead-form') and not (self.title or self.text):
            raise ValueError('semantic blocks require visible content')
        return self


class Section(Contract):
    id: Key
    role: Literal['hero', 'about', 'services', 'gallery', 'faq', 'contact', 'products', 'testimonials', 'custom']
    layout: Literal['full', 'contained', 'editorial', 'asymmetric'] = 'contained'
    required: bool = True
    blocks: list[Block] = Field(min_length=1, max_length=24)


class Page(Contract):
    id: Key
    path: Route
    title: Text
    sections: list[Section] = Field(min_length=1, max_length=32)


class SiteSpec(Contract):
    schema_version: Literal['1.0'] = '1.0'
    brand: Annotated[str, Field(min_length=1, max_length=120)]
    locale: Literal['ru', 'en'] = 'ru'
    policy: Policy
    design: Design = Field(default_factory=Design)
    assets: list[Asset] = Field(default_factory=list, max_length=128)
    pages: list[Page] = Field(min_length=1, max_length=20)

    @model_validator(mode='after')
    def validate_graph(self):
        def unique(values, name):
            if len(values) != len(set(values)):
                raise ValueError('duplicate ' + name)
        unique([p.id for p in self.pages], 'page id')
        unique([p.path for p in self.pages], 'route')
        unique([a.id for a in self.assets], 'asset id')
        if sum(p.path == '/' for p in self.pages) != 1:
            raise ValueError('exactly one home route is required')
        if (self.policy.site_type == 'landing') != (len(self.pages) == 1):
            raise ValueError('page count conflicts with site type')
        assets = {a.id: a for a in self.assets}
        used = set()
        required_kinds = set()
        count = 0
        for page in self.pages:
            unique([s.id for s in page.sections], 'section id')
            if page.path == '/' and not any(s.role == 'hero' and s.required for s in page.sections):
                raise ValueError('home requires a hero')
            ids = []
            pending = [(b, 1, s.required) for s in page.sections for b in s.blocks]
            while pending:
                b, depth, required = pending.pop()
                count += 1
                if depth > 6 or count > 512:
                    raise ValueError('composition budget exceeded')
                ids.append(b.id)
                if b.motion != 'none' and self.policy.motion == 'disabled':
                    raise ValueError('motion is disabled')
                if b.asset_id:
                    a = assets.get(b.asset_id)
                    if a is None:
                        raise ValueError('unknown asset reference')
                    if (b.kind == 'scene3d') != (a.kind == 'model3d'):
                        raise ValueError('asset kind incompatible with block')
                    if a.kind != 'image' and getattr(self.policy, a.kind) == 'disabled':
                        raise ValueError('asset kind disabled by policy')
                    used.add(a.id)
                    if required and a.required:
                        required_kinds.add(a.kind)
                pending.extend((child, depth + 1, required) for child in b.children)
            unique(ids, 'block id within page')
        if used != set(assets):
            raise ValueError('unused asset declarations')
        for kind in ('model3d', 'video'):
            if getattr(self.policy, kind) == 'required' and kind not in required_kinds:
                raise ValueError('required media missing from required section: ' + kind)
        return self


def validate_proposal(intent: Intent, raw: dict) -> SiteSpec:
    """The trusted request policy is authoritative, not the AI proposal."""
    spec = SiteSpec.model_validate(raw)
    if spec.policy != resolve_defaults(intent):
        raise ValueError('proposal conflicts with trusted request policy')
    return spec
