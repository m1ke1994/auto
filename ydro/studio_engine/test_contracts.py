import unittest
from copy import deepcopy
from pydantic import ValidationError
from studio_engine.contracts import Intent, SiteSpec, resolve_defaults, validate_proposal


def sample():
    return {'brand': 'Studio', 'policy': resolve_defaults(Intent()).model_dump(),
            'pages': [{'id': 'home', 'path': '/', 'title': 'Home', 'sections': [
                {'id': 'hero', 'role': 'hero', 'blocks': [{'id': 'title', 'kind': 'text', 'title': 'Studio'}]}]}]}


class ContractsTest(unittest.TestCase):
    def reject(self, change):
        raw = sample()
        change(raw)
        with self.assertRaises(ValidationError):
            SiteSpec.model_validate(raw)

    def test_roundtrip(self):
        spec = SiteSpec.model_validate(sample())
        self.assertEqual(spec, SiteSpec.model_validate_json(spec.model_dump_json()))
        self.assertIn('$defs', SiteSpec.model_json_schema())

    def test_defaults(self):
        p = resolve_defaults(Intent())
        self.assertEqual((p.site_type, p.model3d, p.motion), ('landing', 'disabled', 'optional'))
        self.assertEqual(resolve_defaults(Intent(explicit_3d=True)).model3d, 'required')
        self.assertEqual(resolve_defaults(Intent(media_mode='3d')).model3d, 'required')
        self.assertEqual(resolve_defaults(Intent(media_mode='hybrid')).model3d, 'optional')
        self.assertEqual(resolve_defaults(Intent(animation=False)).motion, 'disabled')
        for mode in ('photo', 'video'):
            with self.assertRaises(ValueError):
                resolve_defaults(Intent(media_mode=mode, explicit_3d=True))
        with self.assertRaises(ValueError):
            resolve_defaults(Intent(media_mode='3d', explicit_video=True))

    def test_invalid_contracts(self):
        changes = [lambda d: d.update(extra='x'), lambda d: d.update(schema_version='2'),
                   lambda d: d['pages'][0].update(path='/../x'),
                   lambda d: d['policy'].update(site_type='multipage'),
                   lambda d: d['policy'].update(model3d='required'),
                   lambda d: d['policy'].update(video='required'),
                   lambda d: d['pages'][0]['sections'][0].update(required=False),
                   lambda d: d['pages'][0]['sections'][0]['blocks'][0].update(kind='grid'),
                   lambda d: d['pages'][0]['sections'][0]['blocks'][0].update(kind='media', asset_id='missing'),
                   lambda d: d['pages'][0]['sections'][0]['blocks'][0].update(css='position:fixed'),
                   lambda d: d['pages'][0]['sections'][0]['blocks'][0].update(scene={}),
                   lambda d: d.update(assets=[{'id': 'unused', 'kind': 'image', 'description': 'image'}])]
        for i, change in enumerate(changes):
            with self.subTest(case=i):
                self.reject(change)

    def test_multipage(self):
        raw = sample()
        raw['policy']['site_type'] = 'multipage'
        second = deepcopy(raw['pages'][0])
        second.update(id='rooms', path='/rooms', title='Rooms')
        raw['pages'].append(second)
        self.assertEqual(len(SiteSpec.model_validate(raw).pages), 2)
        second['path'] = '/'
        with self.assertRaises(ValidationError):
            SiteSpec.model_validate(raw)

    def test_model_required(self):
        raw = sample()
        raw['policy']['model3d'] = 'required'
        raw['assets'] = [{'id': 'car', 'kind': 'model3d', 'description': 'sports car'}]
        raw['pages'][0]['sections'][0]['blocks'].append({'id': 'model', 'kind': 'scene3d', 'asset_id': 'car', 'scene': {}})
        self.assertEqual(SiteSpec.model_validate(raw).assets[0].kind, 'model3d')
        for field in ('optional', 'disabled'):
            invalid = deepcopy(raw)
            if field == 'optional':
                invalid['assets'][0]['required'] = False
            else:
                invalid['policy']['model3d'] = 'disabled'
            with self.assertRaises(ValidationError):
                SiteSpec.model_validate(invalid)

    def test_trusted_policy(self):
        self.assertEqual(validate_proposal(Intent(), sample()).brand, 'Studio')
        with self.assertRaises(ValueError):
            validate_proposal(Intent(explicit_3d=True), sample())

    def test_composition_variants(self):
        for kind in ('grid', 'split', 'stack', 'bento'):
            raw = sample()
            blocks = raw['pages'][0]['sections'][0]['blocks']
            blocks[:] = [{'id': 'composition', 'kind': kind, 'children': blocks[:]}]
            self.assertEqual(SiteSpec.model_validate(raw).pages[0].sections[0].blocks[0].kind, kind)
            blocks[0]['children'].append(deepcopy(blocks[0]['children'][0]))
            with self.assertRaises(ValidationError):
                SiteSpec.model_validate(raw)


if __name__ == '__main__':
    unittest.main()
