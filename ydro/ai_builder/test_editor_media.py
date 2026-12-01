import base64
import io
import unittest
from PIL import Image
from .editor_media import public_images, replace_image, sanitize_image

class EditorMediaTests(unittest.TestCase):
    def encoded(self):
        b=io.BytesIO()
        Image.new('RGB',(64,64),'red').save(b,format='PNG')
        return base64.b64encode(b.getvalue()).decode()

    def test_replace_and_repeat(self):
        original=b'''<template><section data-tn-section="home"><img :src="heroImage" alt="Old photo" class="hero-image"/><img src="/assets/second.webp" title="contains src='wrong'"/></section></template>'''
        files={'src/App.vue':original,'src/style.css':b'body{}'}
        fields=public_images(files)
        self.assertEqual(len(fields),2)
        self.assertEqual(fields[0]['section'],'home')
        updated=replace_image(files,{'id':fields[0]['id'],'text':'New & photo','image_b64':self.encoded()})
        self.assertEqual(files['src/App.vue'],original)
        self.assertIn(b'alt="New &amp; photo"',updated['src/App.vue'])
        self.assertIn(b'class="hero-image"',updated['src/App.vue'])
        self.assertIn(b'title="contains src=\'wrong\'"',updated['src/App.vue'])
        self.assertEqual(len([k for k in updated if k.startswith('public/tn-editor-media/')]),1)
        again=public_images(updated)[0]
        self.assertNotEqual(again['id'],fields[0]['id'])
        result=replace_image(updated,{'id':again['id'],'text':'Second photo','image_b64':self.encoded()})
        self.assertIn(b'alt="Second photo"',result['src/App.vue'])

    def test_reject_dynamic_and_invalid(self):
        source=b'''<template><section><img v-for="x in photos" :src="x.url" alt="Loop"/><img src="https://evil.example/x" alt="External"/><picture><img src="/x.jpg" alt="Picture"/></picture><img :src="image" :alt="dynamic"/><img src="/safe.jpg" alt="Safe"/></section></template>'''
        files={'src/App.vue':source}
        self.assertEqual([x['alt'] for x in public_images(files)],['Safe'])
        field=public_images(files)[0]
        for data in ('not base64!',base64.b64encode(b'<svg></svg>').decode()):
            with self.assertRaises(ValueError):
                replace_image(files,{'id':field['id'],'text':'Safe','image_b64':data})
        with self.assertRaises(ValueError):
            replace_image(files,{'id':field['id'],'text':'{{unsafe}}','image_b64':self.encoded()})
        with self.assertRaises(ValueError):
            replace_image(files,{'id':'x','text':'Safe','image_b64':self.encoded()})

    def test_no_alt(self):
        files={'src/pages/portfolio.vue':b'<template><section><img src="/a.jpg" /></section></template>'}
        field=public_images(files)[0]
        self.assertEqual(field['page'],'portfolio')
        result=replace_image(files,{'id':field['id'],'text':'Portfolio','image_b64':self.encoded()})
        self.assertIn(b'alt="Portfolio"',result['src/pages/portfolio.vue'])

    def test_sanitize_rejects_animation_and_oversize(self):
        buf=io.BytesIO()
        Image.new('RGB',(32,32),'blue').save(buf,format='GIF')
        with self.assertRaises(ValueError):
            sanitize_image(base64.b64encode(buf.getvalue()).decode())

    def test_gallery_item_replacement_isolated_to_selected_object(self):
        source=b'''<script setup>\nimport first from './media/first.webp'\nimport second from './media/second.webp'\nconst collectionItems = [\n  { title: 'One', image: first, alt: 'First watch' },\n  { title: 'Two', image: second, alt: 'Second watch' }\n]\n</script><template><section id="services" data-tn-section="services"><img v-for="item in collectionItems" :src="item.image" :alt="item.alt" /></section></template>'''
        files={'src/App.vue':source,'src/media/first.webp':b'old','src/media/second.webp':b'old2'}
        fields=public_images(files)
        self.assertEqual(len(fields),2)
        self.assertEqual(fields[0]['section'],'services')
        updated=replace_image(files,{'id':fields[0]['id'],'text':'New first watch','image_b64':self.encoded()})
        text=updated['src/App.vue'].decode()
        self.assertIn("image: tnEditorMedia",text)
        self.assertIn("image: second",text)
        self.assertIn("alt: 'New first watch'",text)
        self.assertEqual(len([k for k in updated if k.startswith('src/media/tn-editor-')]),1)
        buf=io.BytesIO()
        Image.new('RGB',(4097,16),'blue').save(buf,format='PNG')
        with self.assertRaises(ValueError):
            sanitize_image(base64.b64encode(buf.getvalue()).decode())
