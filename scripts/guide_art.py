"""Draw the "Show me how" pictures (2026-12-02): simple sketches of the screens a person sees while connecting their AI
or making an email app password. Sketches, not screenshots: no other company's logo or page is copied, and they don't
go stale when those pages change. Run: python scripts/guide_art.py  (writes autoapply/static/guide-art/*.svg)
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parents[1] / "autoapply" / "static" / "guide-art"
W, H = 560, 210
INK, INK2, LINE, PAPER, BAR, ACCENT, SOFT = "#1d2420", "#5f665e", "#d9d2c4", "#fffefb", "#efe9de", "#0f6e66", "#dfeee8"
TERM, TERM_INK, TERM_DIM = "#18211e", "#e9f1ee", "#8ea29b"
FONT = "font-family=\"Figtree, system-ui, sans-serif\""


def text(x, y, s, size=15, fill=INK, weight=400, mono=False, anchor="start"):
    fam = 'font-family="ui-monospace, Menlo, monospace"' if mono else FONT
    return (f'<text x="{x}" y="{y}" {fam} font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}">{escape(s)}</text>')


def window(title, body, dark=False):
    bg, ink = (TERM, TERM_DIM) if dark else (PAPER, INK2)
    return (f'<rect x="8" y="8" width="{W - 16}" height="{H - 16}" rx="12" fill="{bg}" stroke="{LINE}"/>'
            f'<path d="M8 20a12 12 0 0 1 12-12h{W - 40}a12 12 0 0 1 12 12v18H8z" fill="{"#22302b" if dark else BAR}"/>'
            + "".join(f'<circle cx="{28 + i * 16}" cy="23" r="4.5" fill="{c}"/>' for i, c in enumerate(("#e0a39b", "#e6c98d", "#a9cfa0")))
            + text(W / 2, 28, title, 13, ink, anchor="middle") + body)


def button(x, y, w, label, primary=True, ring=False):
    fill, ink = (ACCENT, "#fff") if primary else (PAPER, INK)
    out = f'<rect x="{x}" y="{y}" width="{w}" height="40" rx="10" fill="{fill}" stroke="{ACCENT if primary else LINE}"/>'
    if ring:
        out = f'<rect x="{x - 6}" y="{y - 6}" width="{w + 12}" height="52" rx="14" fill="none" stroke="{ACCENT}" stroke-width="2.5" stroke-dasharray="5 4"/>' + out
    return out + text(x + w / 2, y + 26, label, 15, ink, 600, anchor="middle")


def field(x, y, w, value, label=None, mono=False, ring=False):
    out = text(x, y - 8, label, 13, INK2) if label else ""
    out += f'<rect x="{x}" y="{y}" width="{w}" height="40" rx="8" fill="#fff" stroke="{ACCENT if ring else LINE}" stroke-width="{2 if ring else 1}"/>'
    return out + text(x + 12, y + 26, value, 16, INK, mono=mono)


def svg(body, label):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
            f'aria-label="{escape(label)}">{body}</svg>\n')


ART = {
    # ChatGPT: the device sign-in on the welcome step
    "chatgpt-1": ("jobsearchPal's Connect your AI step with the Sign in with ChatGPT button",
                  window("jobsearchPal · Connect your AI",
                         text(40, 76, "ChatGPT subscription", 17, INK, 700) + text(40, 102, "Start, open the link on any device, and enter the code.", 14, INK2)
                         + button(40, 128, 210, "Sign in with ChatGPT", ring=True))),
    "chatgpt-2": ("A link and a short code shown on the page",
                  window("jobsearchPal · Connect your AI",
                         text(40, 80, "Open this link on any phone or computer:", 14, INK2) + text(40, 106, "https://auth.openai.com/…", 16, ACCENT, 600)
                         + text(40, 146, "Code:", 14, INK2) + f'<rect x="88" y="124" width="150" height="36" rx="8" fill="{SOFT}"/>'
                         + text(163, 149, "ABCD-1234", 20, INK, 700, mono=True, anchor="middle"))),
    "chatgpt-3": ("The sign-in page asking for the code, with a Continue button",
                  window("Your browser",
                         text(W / 2, 74, "Enter the code from your device", 17, INK, 700, anchor="middle")
                         + field(180, 92, 200, "ABCD-1234", mono=True, ring=True) + button(220, 146, 120, "Continue"))),
    # Claude: a token made in Terminal, pasted on the welcome step
    "claude-1": ("A Terminal window with the command claude setup-token typed in",
                 window("Terminal",
                        text(32, 76, "$ curl -fsSL https://claude.ai/install.sh | bash", 14, TERM_DIM, mono=True)
                        + text(32, 100, "Claude Code installed.", 14, TERM_DIM, mono=True)
                        + text(32, 136, "$ claude setup-token", 17, TERM_INK, 700, mono=True)
                        + f'<rect x="246" y="122" width="10" height="20" fill="{TERM_INK}"/>', dark=True)),
    "claude-2": ("Terminal showing a long code that starts with sk-ant, ready to copy",
                 window("Terminal",
                        text(32, 76, "Your token:", 14, TERM_DIM, mono=True)
                        + f'<rect x="26" y="90" width="{W - 70}" height="40" rx="8" fill="#22302b" stroke="{ACCENT}" stroke-width="2"/>'
                        + text(40, 116, "sk-ant-oat01-•••••••••••••••••••••••••", 16, TERM_INK, mono=True)
                        + text(32, 164, "Select it, then copy (Cmd+C on a Mac).", 14, TERM_DIM), dark=True)),
    "claude-3": ("The token pasted into the box on jobsearchPal, and the Save and check button",
                 window("jobsearchPal · Connect your AI",
                        field(40, 84, 330, "sk-ant-oat01-•••••••••", label="Token", mono=True, ring=True)
                        + button(390, 84, 140, "Save and check"))),
    # Email: Google's 2-Step Verification, then an app password
    "gmail-1": ("Your Google account's 2-Step Verification page with the switch turned on",
                window("Your Google account · Security",
                       text(40, 82, "2-Step Verification", 18, INK, 700) + text(40, 108, "A second step when you sign in, like a code on your phone.", 14, INK2)
                       + f'<rect x="40" y="128" width="64" height="34" rx="17" fill="{ACCENT}"/><circle cx="87" cy="145" r="13" fill="#fff"/>'
                       + text(118, 151, "On", 16, INK, 700))),
    "gmail-2": ("The App passwords page with jobsearchPal typed as the name and a Create button",
                window("Your Google account · App passwords",
                       text(40, 80, "To create a new app password, type a name:", 14, INK2)
                       + field(40, 96, 300, "jobsearchPal", ring=True) + button(360, 96, 110, "Create"))),
    "gmail-3": ("A box showing a 16-letter app password to copy",
                window("Your Google account · App passwords",
                       text(40, 80, "Your app password:", 14, INK2)
                       + f'<rect x="40" y="94" width="300" height="46" rx="10" fill="{SOFT}"/>'
                       + text(190, 124, "abcd efgh ijkl mnop", 20, INK, 700, mono=True, anchor="middle")
                       + text(40, 172, "Copy all 16 letters. The spaces don't matter.", 14, INK2))),
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (label, body) in ART.items():
        (OUT / f"{name}.svg").write_text(svg(body, label))
    print(f"wrote {len(ART)} pictures to {OUT}")


if __name__ == "__main__":
    main()
