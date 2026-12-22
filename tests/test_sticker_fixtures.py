"""Synthetic, independently verifiable test data, never personal screenshots."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from PIL import Image,ImageDraw
import sticker_fixtures as sf
import sticker_match as sm
import prepare_assets as assets

def scene(kind,phase=0,pos=(90,220),size=110):
    image=Image.new('RGB',(393,852),(246,247,247))
    image.paste(sf.frame(kind,phase).resize((size,size)),pos)
    return image

class GeneratedStickers(unittest.TestCase):
    def test_keyboard_overlay_dismissal_checks_verified_empty_area(self):
        import message_actions as act
        p=Mock(role='A',w=393,h=852)
        p.find.return_value=[{'rect':dict(y=250,height=149)}]
        # Two steady reads, then a delayed keyboard animation after just one tap.
        p.field.side_effect=[{'rect':dict(y=y)} for y in (435,435,435,775)]
        ui=act._UI(p,{},None,None)
        clear=Image.new('RGB',(393,852),(237,237,237))
        with patch.object(act,'value',return_value=''),patch.object(act,'require_clear'), \
                patch.object(act.time,'sleep'),patch.object(sm,'screen',return_value=clear):
            ui.collapse_input()
        p.req.assert_called_once_with('/wda/tap',{'x':102,'y':324})

    def test_keyboard_retracts_during_check_no_tap(self):
        import message_actions as act
        p=Mock(role='A',w=393,h=852)
        p.find.return_value=[{'rect':dict(y=250,height=149)}]
        p.field.side_effect=[{'rect':dict(y=y)} for y in (435,520,775)]
        with patch.object(act,'value',return_value=''),patch.object(act,'require_clear'), \
                patch.object(act.time,'sleep'),patch.object(sm,'screen'):
            act._UI(p,{},None,None).collapse_input()
        p.req.assert_not_called()

    def test_never_tap_over_content(self):
        import message_actions as act
        p=Mock(role='A',w=393,h=852)
        p.find.return_value=[{'rect':dict(y=250,height=149)}]
        p.field.return_value={'rect':dict(y=435)}
        clear=Image.new('RGB',(393,852),(237,237,237))
        occluded=clear.copy()
        ImageDraw.Draw(occluded).ellipse((97,312,110,335),fill=(76,135,222))
        with patch.object(act,'value',return_value=''),patch.object(act,'require_clear'), \
                patch.object(sm,'screen',side_effect=[clear,occluded]),self.assertRaises(RuntimeError):
            act._UI(p,{},None,None).collapse_input()
        p.req.assert_not_called()

    def test_isolated_app_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            assets.stage_project(work,stickers=True)
            folder=work/'fixtures'/'stickers'
            self.assertEqual(sf.validate(folder),sf.validate())
            self.assertEqual(assets.validate_assets(work/'fixtures'),assets.validate_assets())
            (folder/'WX-G.gif').write_bytes((folder/'WX-S.png').read_bytes())
            with self.assertRaises(ValueError):sf.validate(folder)
    def test_templates_are_distinct(self):
        for kind,other in [('gif','sticker'),('sticker','gif')]:
            for size in (43,70,97,135):
                image=scene(kind,size=size)
                self.assertEqual(len(sm.locate(image,kind)),1)
                self.assertEqual(sm.locate(image,other),[])
                self.assertEqual(sm.locate(Image.new('RGB',(90,90),sf.PALETTES[kind][0]),kind),[])
                image.paste(sf.frame(kind).resize((size,size)),(240,380))
                self.assertEqual(len(sm.locate(image,kind)),2)
    def test_static_gif_preview_is_not_motion(self):
        p=Mock(w=393)
        rect=dict(x=80,y=204,width=180,height=140)
        with patch.object(sm,'screen',return_value=scene('gif')),patch.object(sm.time,'sleep'):
            self.assertFalse(sm.match_chat(p,rect,670,'gif'))
        with patch.object(sm,'screen',side_effect=[scene('gif'),scene('gif',2)]),patch.object(sm.time,'sleep'):
            self.assertTrue(sm.match_chat(p,rect,670,'gif'))
    def test_unrelated_bubble_does_not_count(self):
        with patch.object(sm,'screen',return_value=scene('sticker')):
            self.assertFalse(sm.match_chat(Mock(w=393),dict(x=12,y=350,width=320,height=140),706,'sticker'))
    def test_duplicates_and_swaps(self):
        image=scene('gif',pos=(115,584),size=64)
        with self.assertRaises(RuntimeError):sm.candidates(image)
        image.paste(sf.frame('sticker').resize((64,64)),(211,584))
        pair=sm.candidates(image)
        self.assertAlmostEqual(pair['gif'][0],147,delta=2)
        self.assertAlmostEqual(pair['sticker'][0],243,delta=2)
        image.paste(sf.frame('gif').resize((64,64)),(307,584))
        with self.assertRaises(RuntimeError):sm.candidates(image)
