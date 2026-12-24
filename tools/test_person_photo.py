import unittest
from PIL import Image
from person_photo import CHIN, fit, placeholder


class PersonPhotoTest(unittest.TestCase):
    def test_placeholder_size(self):
        self.assertEqual(placeholder("阿斯拉夫").size, (1080, 1000))

    def test_fit_size_and_chin_above_strip(self):
        for size, chin in (((669, 892), .64), ((973, 1298), .74), ((3000, 2000), .5), ((279, 387), .75)):
            im = Image.new("RGB", size, (200, 200, 200))
            y = int(size[1] * chin)
            im.paste((255, 0, 0), (0, y - 3, size[0], y + 3))
            out = fit(im, chin)
            self.assertEqual(out.size, (1080, 1000))
            reds = [j for j in range(1000) if out.getpixel((540, j))[0] > 215 and out.getpixel((540, j))[1] < 60]
            self.assertTrue(reds and max(reds) <= CHIN + 8, (size, reds))


if __name__ == "__main__":
    unittest.main()
