import json
from types import SimpleNamespace as NS
from unittest.mock import patch
from django.test import SimpleTestCase
from agents import engine
from agents.prompts import FALLBACK, has_devanagari, language_rule, LATIN_RULE, DEVANAGARI_RULE

BIZ = NS(name="T", bot_persona="", knowledge_base="Fees: ask staff.")
CONTACT = NS(name="", attributes={})


def _hist(text):
    return [NS(sender="contact", body=text)]


def _raw(reply):
    return json.dumps({"reply": reply, "needs_staff": False, "pause_ai": False, "reason": "",
                       "wants_consultation": False, "details": {}})


class LanguageTests(SimpleTestCase):
    def test_script_detection(self):
        self.assertFalse(has_devanagari("Master ani fee kati ho charge"))
        self.assertTrue(has_devanagari("शुल्क कति हो"))
        self.assertEqual(language_rule("fee kati ho"), LATIN_RULE)
        self.assertEqual(language_rule("fee कति हो"), DEVANAGARI_RULE)

    def test_instruction_is_sent_with_the_conversation(self):
        with patch.object(engine, "_call", return_value=_raw("Fee ko barema staff le bhancha.")) as call:
            engine.ask(BIZ, CONTACT, _hist("Master ani fee kati ho charge"))
        sent = call.call_args[0][1]
        self.assertEqual(sent[-1]["content"], LATIN_RULE)

    def test_wrong_script_is_retried_then_accepted(self):
        replies = [_raw("माफ गर्नुहोस्, जानकारी छैन।"), _raw("Maaf garnus, jankari chaina.")]
        with patch.object(engine, "_call", side_effect=replies) as call:
            out = engine.ask(BIZ, CONTACT, _hist("Master ani fee kati ho charge"))
        self.assertEqual(out["reply"], "Maaf garnus, jankari chaina.")
        self.assertEqual(call.call_count, 2)

    def test_wrong_script_twice_falls_back_to_english(self):
        with patch.object(engine, "_call", side_effect=[_raw("नमस्ते"), _raw("नमस्ते")]):
            out = engine.ask(BIZ, CONTACT, _hist("fee kati ho"))
        self.assertEqual(out["reply"], FALLBACK)
        self.assertTrue(out["needs_staff"])

    def test_devanagari_student_gets_devanagari_without_retry(self):
        with patch.object(engine, "_call", return_value=_raw("शुल्क स्टाफले बताउनेछ।")) as call:
            out = engine.ask(BIZ, CONTACT, _hist("शुल्क कति हो"))
        self.assertEqual(call.call_count, 1)
        self.assertTrue(has_devanagari(out["reply"]))
        self.assertEqual(call.call_args[0][1][-1]["content"], DEVANAGARI_RULE)
