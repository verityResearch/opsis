"""python3 -B -m unittest discover -s experimental/stereo -v   (from the repository root)"""
import random
import unittest

import stereo as S


def pair(w, h, d):
    """Random texture seen by two eyes with a uniform disparity of d pixels."""
    rng = random.Random(1)
    wide = [[bytes(rng.randrange(256) for _ in range(3)) for _ in range(w + d)] for _ in range(h)]
    return (b"".join(b"".join(row[:w]) for row in wide), b"".join(b"".join(row[d:]) for row in wide))


class MatchTests(unittest.TestCase):
    def test_uniform_shift_is_recovered(self):
        left, right = pair(96, 24, 7)
        for support in (0, S.SUPPORT):
            disp = S.match(left, right, 96, 24, support)
            inner = [disp[y * 96 + x] for y in range(2, 22) for x in range(16, 88)]
            known = [d for d in inner if d is not None]
            self.assertGreater(len(known), 0.9 * len(inner))
            self.assertGreater(sum(abs(d - 7) <= 1 for d in known), 0.95 * len(known))

    def test_support_mask_drops_other_colours(self):
        red, green = bytes((200, 20, 20)), bytes((20, 200, 20))
        rgb = (red * 3 + green * 3) * 5
        mask = S.similar(rgb, 6, 5, S.SUPPORT)[2 * 6 + 2]
        self.assertEqual(mask.bit_count(), 15)  # the 5x5 window minus two green columns

    def test_depth_tile_marks_unknown_red(self):
        self.assertEqual(S.depth_tile([None, S.MAXD]), b"\xff\x00\x00\xff\xff\xff")


if __name__ == "__main__":
    unittest.main()
