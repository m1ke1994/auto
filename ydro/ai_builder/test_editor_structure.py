import unittest
from .editor_structure import structure_catalog,apply_structure

class StructureTests(unittest.TestCase):
    def setUp(self):
        self.files={'src/App.vue':b'<template><main><section id="home" data-tn-section="home">Hero</section>\n<section id="about" data-tn-section="about">About</section>\n<section id="gallery" data-tn-section="gallery">Photos</section>\n<section id="services" data-tn-section="services">Services</section>\n<section id="contacts" data-tn-section="contacts">Contact</section></main></template>','src/style.css':b'body{}'}
    def test_move(self):
        result=apply_structure(self.files,{'action':'up','section_id':'gallery'})
        self.assertEqual([x['id'] for x in structure_catalog(result)['sections']],['home','gallery','about','services','contacts'])
        self.assertEqual(apply_structure(result,{'action':'down','section_id':'gallery'}),self.files)
        with self.assertRaises(ValueError): apply_structure(self.files,{'action':'up','section_id':'about'})
    def test_add_and_delete(self):
        result=apply_structure(self.files,{'action':'add','section_id':'new-story','title':'About & more','body':'Text with <markup> but no execution.'})
        self.assertIn(b'About &amp; more',result['src/App.vue'])
        self.assertIn(b'&lt;markup&gt;',result['src/App.vue'])
        self.assertIn(b'tn-editor-section',result['src/style.css'])
        self.assertIn('new-story',[x['id'] for x in structure_catalog(result)['sections']])
        result=apply_structure(result,{'action':'delete','section_id':'new-story'})
        self.assertEqual(result['src/App.vue'],self.files['src/App.vue'])
        with self.assertRaises(ValueError): apply_structure(self.files,{'action':'delete','section_id':'about'})
    def test_protect_references_and_dynamic(self):
        files={**self.files,'src/components/Header.vue':b'<template><a href="#gallery">Gallery</a></template>'}
        with self.assertRaises(ValueError): apply_structure(files,{'action':'delete','section_id':'gallery'})
        with self.assertRaises(ValueError): apply_structure(self.files,{'action':'add','section_id':'gallery','title':'Title','body':'Long enough text'})
        files={**self.files,'src/App.vue':self.files['src/App.vue'].replace(b'<section id="gallery"',b'<section v-for="item in items" id="gallery"')}
        self.assertNotIn('gallery',[x['id'] for x in structure_catalog(files)['sections']])
    def test_protect_link_to_nested_element(self):
        files={**self.files,'src/App.vue':self.files['src/App.vue'].replace(b'Photos</section>',b'<p id="project-card">Photos</p></section>'),'src/components/Header.vue':b'<template><a href="#project-card">Project</a></template>'}
        self.assertFalse(next(x for x in structure_catalog(files)['sections'] if x['id']=='gallery')['can_delete'])
