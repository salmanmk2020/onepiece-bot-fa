import json
import os
import tempfile
import types
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import bot


class FullSentencesTests(unittest.TestCase):
    def test_short_text_unchanged(self):
        self.assertEqual(bot.full_sentences("One Piece returns."), "One Piece returns.")

    def test_truncates_at_last_complete_sentence(self):
        text = "First sentence here. Second sentence here. Third one is longer."
        self.assertEqual(bot.full_sentences(text, 45),
                         "First sentence here. Second sentence here.")

    def test_short_text_with_ellipsis_is_cleaned(self):
        self.assertEqual(bot.full_sentences("Something happened...", 100), "Something happened")

    def test_cut_without_sentence_end_returns_empty(self):
        self.assertEqual(bot.full_sentences("word " * 60, 40), "")


class MatchingTests(unittest.TestCase):
    def test_categorize_spoiler(self):
        label, spoiler, prio = bot.categorize("One Piece Chapter 1200 Spoilers Leak")
        self.assertEqual(label, bot.CATS[0][1])
        self.assertTrue(spoiler)
        self.assertEqual(prio, 7)

    def test_categorize_does_not_match_arc_inside_march(self):
        label, spoiler, prio = bot.categorize("One Piece March merchandise announced")
        self.assertEqual(label, "📰 خبر")
        self.assertFalse(spoiler)
        self.assertEqual(prio, 6)

    def test_categorize_anime(self):
        label, spoiler, prio = bot.categorize("One Piece Episode 1140 preview")
        self.assertEqual(label, "📺 انیمه")
        self.assertEqual(prio, 5)

    def test_categorize_visual(self):
        label, _, _ = bot.categorize("One Piece official visual illustration")
        self.assertEqual(label, "🎨 تصویر رسمی")

    def test_contains_word_and_plural(self):
        cats = bot.CATS[2][0]
        self.assertTrue(bot.contains_word("one piece chapters today", cats))
        self.assertFalse(bot.contains_word("one piece search begins", bot.CATS[3][0]))

    def test_relevance_handles_hyphen_and_summary(self):
        self.assertTrue(bot.is_relevant(bot.norm_text("One-Piece Film Announced"), ""))
        self.assertFalse(bot.is_relevant("unrelated title", "nothing here"))
        self.assertTrue(bot.is_relevant("anime news", "one piece is here. one piece again."))

    def test_is_dup_requires_same_numbers(self):
        key = "t:onepiecechapter1200spoilers"
        self.assertTrue(bot.is_dup(key, ["t:onepiecechapter1200spoilers"]))
        self.assertFalse(bot.is_dup(key, ["t:onepiecechapter1201spoilers"]))


class UrlAndImageTests(unittest.TestCase):
    def test_real_link_decodes_bing_click(self):
        url = "https://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fexample.com%2Fa"
        self.assertEqual(bot.real_link(url), "https://example.com/a")

    def test_clean_image_url_unescapes_and_resolves(self):
        self.assertEqual(bot.clean_image_url("https://img.example/a.jpg?x=1&amp;y=2"),
                         "https://img.example/a.jpg?x=1&y=2")
        self.assertEqual(bot.clean_image_url("/img/a.jpg", "https://example.com/news/1"),
                         "https://example.com/img/a.jpg")
        self.assertIsNone(bot.clean_image_url("javascript:alert(1)"))

    def test_get_image_from_escaped_summary(self):
        import feedparser
        e = feedparser.FeedParserDict({
            "link": "https://example.com/a",
            "summary": '<p><img src="https://img.example/a.jpg?x=1&amp;y=2"></p>',
        })
        self.assertEqual(bot.get_image(e), "https://img.example/a.jpg?x=1&y=2")


class SeenFileTests(unittest.TestCase):
    def test_save_and_load_roundtrip_is_sorted_and_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "seen.json")
            seen = {"zeta", "alpha", "bday:۱۴۰۵", "🚨"}
            bot.save_seen(path, seen)
            with open(path, encoding="utf-8") as f:
                raw = f.read()
            self.assertEqual(json.loads(raw), sorted(seen))
            self.assertIn("🚨", raw)
            self.assertEqual(bot.load_seen(path), seen)

    def test_corrupt_seen_file_returns_empty_set(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "seen.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{bad json")
            self.assertEqual(bot.load_seen(path), set())


class BuildAndSendTests(unittest.TestCase):
    def _item(self, spoiler=False):
        e = types.SimpleNamespace(link="https://example.com/news", title="One Piece news")
        return {
            "raw": True, "title": "One Piece news",
            "summary": "First sentence here. " * 30,
            "label": "📖 مانگا", "prio": 2, "spoiler": spoiler,
            "e": e, "keys": ["https://example.com/news"],
        }

    def test_long_gemini_summary_is_trimmed_to_caption_limit(self):
        long_summary = " ".join(
            "جمله شماره %d برای آزمایش متن است." % i for i in range(1, 40)
        )
        item = self._item()
        with mock.patch.object(bot, "GEMINI_KEY", ""), \
                mock.patch.object(bot, "gemini_fa", return_value=("عنوان آزمایشی", long_summary)):
            text = bot.build_text(item)
        self.assertLessEqual(len(text), bot.TG_LIMIT_CAPTION)
        self.assertIn("#OnePiece", text)
        self.assertIn("🔗", text)

    def test_spoiler_wraps_title_and_summary(self):
        item = self._item(spoiler=True)
        with mock.patch.object(bot, "GEMINI_KEY", ""), \
                mock.patch.object(bot, "gemini_fa", return_value=("عنوان", "خلاصه.")):
            text = bot.build_text(item)
        self.assertIn("<tg-spoiler><b>عنوان</b></tg-spoiler>", text)
        self.assertIn("<blockquote><tg-spoiler>خلاصه.</tg-spoiler></blockquote>", text)
        self.assertIn("<blockquote>", text)

    def test_short_post_uses_send_photo(self):
        item = {"text": "hello", "spoiler": True}
        with mock.patch.object(bot, "telegram_api", return_value=True) as api:
            self.assertTrue(bot.send(item, "https://img.example/a.jpg"))
        self.assertEqual(api.call_args.args[0], "sendPhoto")
        self.assertEqual(api.call_args.args[1]["has_spoiler"], "true")

    def test_long_post_falls_back_to_text_message(self):
        item = {"text": "x" * (bot.TG_LIMIT_CAPTION + 50), "spoiler": False}
        with mock.patch.object(bot, "telegram_api", return_value=True) as api:
            self.assertTrue(bot.send(item, "https://img.example/a.jpg"))
        self.assertEqual(api.call_args.args[0], "sendMessage")

    def test_too_long_post_is_not_sent(self):
        item = {"text": "x" * (bot.TG_LIMIT_TEXT + 1), "spoiler": False}
        with mock.patch.object(bot, "telegram_api", return_value=True) as api:
            self.assertFalse(bot.send(item, None))
        api.assert_not_called()

    def test_album_uses_send_media_group(self):
        item = {"text": "caption",
                "photos": ["https://img.example/1.jpg", "https://img.example/2.jpg"],
                "spoiler": False}
        with mock.patch.object(bot, "telegram_api", return_value=True) as api:
            self.assertTrue(bot.send(item, item["photos"][0]))
        self.assertEqual(api.call_args.args[0], "sendMediaGroup")
        media = json.loads(api.call_args.args[1]["media"])
        self.assertEqual(len(media), 2)
        self.assertEqual(media[0]["type"], "photo")
        self.assertEqual(media[0]["caption"], "caption")
        self.assertEqual(media[0]["parse_mode"], "HTML")
        self.assertNotIn("caption", media[1])

    def test_album_falls_back_to_cover_photo(self):
        item = {"text": "caption",
                "photos": ["https://img.example/1.jpg", "https://img.example/2.jpg"],
                "spoiler": False}
        with mock.patch.object(bot, "telegram_api", side_effect=[False, True]) as api:
            self.assertTrue(bot.send(item, item["photos"][0]))
        self.assertEqual([c.args[0] for c in api.call_args_list],
                         ["sendMediaGroup", "sendPhoto"])

    def test_footer_contains_clickable_channel_username(self):
        with mock.patch.object(bot, "CHANNEL", "@op_test"), \
                mock.patch.object(bot, "CHANNEL_USERNAME", ""):
            footer = bot.post_footer()
        self.assertIn('href="https://t.me/op_test"', footer)
        self.assertIn("@op_test", footer)
        self.assertIn("📣 کانال:", footer)

    def test_footer_shows_channel_id_or_username_env(self):
        with mock.patch.object(bot, "CHANNEL", "-100123456"), \
                mock.patch.object(bot, "CHANNEL_USERNAME", ""):
            self.assertIn("-100123456", bot.post_footer())
        with mock.patch.object(bot, "CHANNEL", "-100123456"), \
                mock.patch.object(bot, "CHANNEL_USERNAME", "@my_channel"):
            self.assertIn("https://t.me/my_channel", bot.post_footer())


class CharacterTests(unittest.TestCase):
    def test_character_data_ids_are_unique(self):
        ids = [c[0] for c in bot.CHARACTERS]
        self.assertEqual(len(ids), len(set(ids)))

    def test_character_hashtag(self):
        self.assertEqual(bot.character_hashtag("نیکو رابین"), "#نیکو_رابین")
        self.assertEqual(bot.character_hashtag("مانکی دی. لوفی"), "#مانکی_دی_لوفی")
        self.assertEqual(bot.character_hashtag("بون کلی (بن‌سام)"), "#بون_کلی_بن_سام")

    def test_pinterest_image_urls_filters_and_dedupes(self):
        pins = [
            {"type": "pin", "images": {
                "736x": {"url": "https://i.pinimg.com/736x/aa/bb/111.jpg"},
                "orig": {"url": "https://i.pinimg.com/originals/aa/bb/111.jpg"}}},
            {"type": "pin", "images": {
                "474x": {"url": "https://i.pinimg.com/474x/aa/bb/111.jpg"}}},
            {"type": "pin", "is_video": True, "images": {
                "736x": {"url": "https://i.pinimg.com/736x/cc/dd/222.jpg"}}},
            {"type": "pin", "images": {
                "orig": {"url": "https://i.pinimg.com/originals/ee/ff/333.png"}}},
            {"type": "story", "images": {
                "736x": {"url": "https://i.pinimg.com/736x/gg/hh/444.jpg"}}},
            {"type": "pin", "images": {
                "736x": {"url": "https://example.com/555.jpg"}}},
            {"type": "pin", "images": {
                "736x": {"url": "https://i.pinimg.com/736x/ii/jj/666.webp"}}},
            {"type": "pin", "images": {
                "736x": {"url": "https://i.pinimg.com/736x/kk/ll/777.jpg"}}},
            {"type": "pin", "images": {
                "736x": {"url": "https://i.pinimg.com/736x/mm/nn/888.jpg"}}},
        ]
        self.assertEqual(
            bot.pinterest_image_urls(pins, limit=3),
            ["https://i.pinimg.com/736x/aa/bb/111.jpg",
             "https://i.pinimg.com/originals/ee/ff/333.png",
             "https://i.pinimg.com/736x/kk/ll/777.jpg"],
        )

    def test_character_item_builds_single_character_pinterest_album(self):
        now = datetime(2026, 12, 24, 8, 0, tzinfo=ZoneInfo("Asia/Tehran"))
        key = "char:2026-12-24"
        _, fa_name, en_name, _, _ = bot.CHARACTERS[
            now.date().toordinal() % len(bot.CHARACTERS)]
        photos = ["https://i.pinimg.com/736x/%d.jpg" % i
                  for i in range(bot.CHARACTERS_PER_DAY)]
        with mock.patch.object(bot, "CHANNEL", "@op_test"), \
                mock.patch.object(bot, "CHANNEL_USERNAME", ""), \
                mock.patch.object(bot, "pinterest_images",
                                  return_value=photos) as pinterest, \
                mock.patch.object(bot, "ani_character_image") as anilist:
            item = bot.character_item(now, set())
            self.assertIsNotNone(item)
            pinterest.assert_called_once_with(
                "one piece " + en_name, limit=bot.CHARACTERS_PER_DAY)
            anilist.assert_not_called()
            self.assertEqual(item["keys"], [key])
            self.assertEqual(len(item["photos"]), bot.CHARACTERS_PER_DAY)
            self.assertEqual(item["image"], photos[0])
            self.assertLessEqual(len(item["text"]), bot.TG_LIMIT_CAPTION)
            self.assertIn("🏴‍☠️", item["text"])
            self.assertIn("شخصیت امروز", item["text"])
            self.assertIn(fa_name, item["text"])
            self.assertIn(en_name, item["text"])
            self.assertIn(bot.character_hashtag(fa_name), item["text"])
            self.assertIn("@op_test", item["text"])
            self.assertIsNone(bot.character_item(now, {key}))

    def test_character_item_falls_back_to_anilist_without_pinterest(self):
        now = datetime(2026, 12, 24, 8, 0, tzinfo=ZoneInfo("Asia/Tehran"))
        with mock.patch.object(bot, "CHANNEL", "@op_test"), \
                mock.patch.object(bot, "CHANNEL_USERNAME", ""), \
                mock.patch.object(bot, "pinterest_images", return_value=[]), \
                mock.patch.object(bot, "ani_character_image",
                                  return_value=("https://img.example/fallback.png",
                                                "https://anilist.co/character/40")):
            item = bot.character_item(now, set())
            self.assertIsNotNone(item)
            self.assertEqual(item["photos"], ["https://img.example/fallback.png"])
            self.assertEqual(item["image"], "https://img.example/fallback.png")

    def test_character_item_returns_none_when_all_image_sources_fail(self):
        now = datetime(2026, 12, 24, 8, 0, tzinfo=ZoneInfo("Asia/Tehran"))
        with mock.patch.object(bot, "pinterest_images", return_value=[]), \
                mock.patch.object(bot, "ani_character_image", return_value=(None, None)):
            self.assertIsNone(bot.character_item(now, set()))


if __name__ == "__main__":
    unittest.main()
