import unittest
from photo_recovery import patch_sources
from block_edit import find_block

class OfflinePhotoTests(unittest.TestCase):
    def fixture(self):
        svg='<svg class="art" viewBox="0 0 640 360"><path d="M0 0L10 10"/></svg>'
        home='<section id="home" data-tn-section="home"><h1>VANTERA</h1></section>'
        about='<section id="about" data-tn-section="about"><h2>Concept</h2>'+svg+'<SceneStory :chapters="chapters"><template #visual="{ item }">'+svg+'</template><template #mobile-visual="{ item, index: chapterIndex }"><CarVisual /></template></SceneStory></section>'
        gallery='<section id="gallery" data-tn-section="gallery"><h2>Gallery</h2><SceneCarousel :items="gallery"><template #slide="{ item,index }"><div>'+svg+'<h3>{{ item.title }}</h3></div></template></SceneCarousel></section>'
        return {"src/App.vue":"<script setup>\nconst chapters=[];const gallery=[]\n</script><template>"+home+about+gallery+"</template>","src/style.css":"body{color:white}"}

    def test_patch_preserves_home_and_captions_and_adds_slot_indices(self):
        files=self.fixture()
        photos=[f"src/media/pexels-{i}.webp" for i in range(1,10)]
        out=patch_sources(files,photos)
        a,b,c=find_block(files,"home")
        x,y,z=find_block(out,"home")
        self.assertEqual(files[a][b:c],out[x][y:z])
        self.assertIn("index: tnPhotoIndex",out["src/App.vue"])
        self.assertIn("chapterIndex",out["src/App.vue"])
        self.assertIn("{{ item.title }}",out["src/App.vue"])
        self.assertEqual(out["src/App.vue"].count("<svg"),0)
        self.assertEqual(out["src/App.vue"].count('<img class="tn-photo-repair'),4)
        self.assertEqual(out["src/App.vue"].count('class="tn-photo-repair-label"'),2)
        self.assertIn("pexels-9.webp",out["src/App.vue"])
        self.assertNotIn("tnRepairPhotos",files["src/App.vue"])

    def test_refuses_ambiguous_gallery(self):
        files=self.fixture()
        files["src/App.vue"]=files["src/App.vue"].replace('viewBox="0 0 640 360"','viewBox="0 0 24 24"')
        with self.assertRaisesRegex(ValueError,"Cannot safely locate"):
            patch_sources(files,[f"src/media/pexels-{i}.webp" for i in range(1,10)])

    def test_refuses_insufficient_photos(self):
        with self.assertRaisesRegex(ValueError,"six or more"):
            patch_sources(self.fixture(),["src/media/pexels-1.webp"])

    def test_existing_slot_aliases_are_preserved(self):
        from photo_recovery import slot_index
        from block_edit import FilmMarkup
        for attribute,expected in (
            ('#visual="slotProps"',"slotProps.index"),
            ('#visual="{item, index: i}"',"i"),
            ('v-slot:visual',"tnPhotoIndex"),
        ):
            with self.subTest(attribute=attribute):
                markup='<template '+attribute+'><svg viewBox="0 0 640 360"/></template>'
                self.assertEqual(slot_index(markup,FilmMarkup(markup).nodes[0])[0],expected)

    def test_project_and_service_carousels_are_not_skipped(self):
        files=self.fixture()
        svg='<svg class="study" viewBox="0 0 640 360"><path d="M0 0L10 10"/></svg>'
        def section(name):
            return '<section id="'+name+'" data-tn-section="'+name+'"><h2>Study</h2><SceneCarousel :items="gallery"><template #slide="{item,index}"><article><h3>{{ item.title }}</h3><p>{{ item.text }}</p>'+svg+'<button><svg viewBox="0 0 24 24"><path d="M0 0"/></svg>Open</button></article></template></SceneCarousel></section>'
        files["src/App.vue"]=files["src/App.vue"].replace("</template></SceneCarousel></section></template>","</template></SceneCarousel></section>"+section("projects")+section("services")+"</template>")
        out=patch_sources(files,[f"src/media/pexels-{i}.webp" for i in range(1,10)])
        for section_name in ("projects","services"):
            name,start,end=find_block(out,section_name)
            block=out[name][start:end]
            self.assertIn('tnRepairPhotos[((index) + 3) % 9]',block)
            self.assertNotIn('viewBox="0 0 640 360"',block)
            self.assertIn('<h3>{{ item.title }}</h3>',block)
            self.assertIn('<p>{{ item.text }}</p>',block)
            self.assertIn('<button><svg viewBox="0 0 24 24">',block)
