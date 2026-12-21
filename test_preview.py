"""Run with python -m unittest test_preview."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.services.preview import find_package, render


class PreviewTests(unittest.TestCase):
    def test_folder_lookup(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "generated" / "example_0020"
            folder.mkdir(parents=True)
            self.assertEqual(find_package(tmp, 20), folder)
            with self.assertRaises(ValueError):
                find_package(tmp, 2)
            (folder.parent / "duplicate_20").mkdir()
            with self.assertRaises(ValueError):
                find_package(tmp, 20)

    def test_shared_segment_and_alignment(self):
        data = dict(topo_id=20, name='test </script>', route_ids=[94, 281],
                    assets=dict(image=dict(width_px=800, height_px=532, mime_type='image/jpeg')),
                    validation=dict(issues=[]),
                    coordinate_system=dict(view_box=[0, 0, 802, 534],
                                           image_pixel_to_svg_matrix=[1, 0, 0, 1, .5, .5]))
        shared = dict(element_type='topo_line', route_ids=[94, 281], element_id='shared')
        package = data, b"photo", '<svg/>', [(0, shared)]
        page = render(package, route=94)
        self.assertNotIn('test </script>', page)
        payload = json.loads(page.split('type="application/json">')[1].split('</script>')[0])
        self.assertEqual(payload['elements'][0]['ids'], [94, 281])
        self.assertEqual(payload['matrix'], [1, 0, 0, 1, .5, .5])
        self.assertEqual(payload['route'], 94)
        with self.assertRaises(ValueError):
            render(package, route=1)
        data['coordinate_system']['image_pixel_to_svg_matrix'] = [0]*6
        with self.assertRaises(ValueError):
            render(package)


if __name__ == "__main__":
    unittest.main()
