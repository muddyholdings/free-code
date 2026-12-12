"""Untrusted text must never be parsed as Rich markup, and an unreadable
history file must not stop the CLI from starting.

free-code 0.3.1 crash reports: MarkupError "closing tag ... doesn't match any
open tag" from print_error and print_tool_result (a tool result or error text
containing "[/str]"-like text), and OSError [Errno 22] from setup_history.
"""
import io
import unittest
from unittest import mock

from rich.console import Console

from free_code.ui import terminal


class MarkupIsEscaped(unittest.TestCase):
    def setUp(self):
        self.buf = io.StringIO()
        self.patch = mock.patch.object(
            terminal, "console", Console(file=self.buf, theme=terminal.THEME, width=200))
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    BAD = "list[str] then [/str] and [bold]x[/italic]"

    def test_error(self):
        terminal.print_error(self.BAD)
        self.assertIn("[/str]", self.buf.getvalue())

    def test_tool_result_full_and_collapsed(self):
        terminal.print_tool_result(self.BAD)
        terminal.print_tool_result((self.BAD + "\n") * 100, collapsed=True)
        self.assertIn("[/str]", self.buf.getvalue())

    def test_info_warning_success_tool_call(self):
        terminal.print_info(self.BAD)
        terminal.print_warning(self.BAD)
        terminal.print_success(self.BAD)
        terminal.print_tool_call("read[/x]", {"path": self.BAD})
        self.assertEqual(self.buf.getvalue().count("[/str]"), 4)


class HistoryFileUnreadable(unittest.TestCase):
    def test_oserror_does_not_raise(self):
        from free_code.ui import prompt
        with mock.patch.object(prompt.readline, "read_history_file",
                               side_effect=OSError(22, "Invalid argument")), \
                mock.patch.object(prompt, "ensure_config_dir", return_value=None), \
                mock.patch("atexit.register", return_value=None):
            prompt.setup_history()


if __name__ == "__main__":
    unittest.main()
