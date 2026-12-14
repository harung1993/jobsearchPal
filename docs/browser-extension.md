# Send to Pal: the browser extension

A small browser extension for Chrome, Edge (and other Chrome-based browsers), Safari on a Mac, and Firefox.
On any job page, press it and the role
lands in your **Roles**, starred, with when it was posted and how many applied when the page shows it. It works with the
desktop app and with a server install.

![Send to Pal over a job posting](images/extension.png)

## Set it up

1. In jobsearchPal, open **Roles > + Add job > Send from your browser**.
2. Download `send-to-pal.zip` and unzip it.
3. In Chrome, open `chrome://extensions`, turn on **Developer mode** (top right), press **Load unpacked** and pick the
   `send-to-pal` folder.
4. Pin it: the puzzle piece in the toolbar, then the pin next to Send to Pal.
5. Press the button once. Copy the **server address** and the **connection code** from the same page into it and
   press **Connect**. Chrome asks to let it reach that address: allow it. The extension checks the code with your
   jobsearchPal before it saves anything, and tells you if it's wrong.

With the desktop app on the same computer you can leave the address empty: it means `http://127.0.0.1:8787`. If the
setup page shows another address, use that one. To change the address later
(a new server, a new network), press **Connection** in the extension, change the address and press **Connect**; the
saved code stays unless you paste a new one.

It isn't in the Chrome Web Store yet, which is why it's loaded by hand.

### Safari on a Mac

1. Download [Send to Pal for Safari](https://github.com/palStack-io/jobsearchPal/releases/latest/download/send-to-pal-safari.zip)
   (also linked from the same setup page), unzip it and move **Send to Pal** to your Applications folder. Apple has
   checked it, so it opens without a warning.
2. Open the **Send to Pal** app once. Then in Safari, choose **Safari > Settings > Extensions** from the menu bar and
   tick **Send to Pal**.
3. Connect it as in step 5 above. The first time you use it, Safari asks to let it read the page and reach your
   jobsearchPal: choose **Always Allow**, or it asks again every day.

To remove it, untick it in Safari's Extensions settings and drag the app to the Bin.

### Firefox

1. Open [Send to Pal on Firefox Add-ons](https://addons.mozilla.org/firefox/addon/send-to-pal/) and press **Add to Firefox**. Mozilla has checked it, and Firefox
   keeps it up to date.
2. Pin it: the puzzle piece in the toolbar, then the gear next to Send to Pal, then **Pin to Toolbar**.
3. Connect it as in step 5 above. Firefox closes the extension while it asks to let it reach your jobsearchPal: allow
   it, then press the Send to Pal button again and it finishes connecting.

### For developers: building it

`packaging/build-safari.sh` wraps `extension/` in the Safari app with Apple's converter and builds it (signed and
notarized with `SIGN_IDENTITY`, `DEVELOPMENT_TEAM` and `NOTARY_PROFILE`). `packaging/build-firefox.sh` lints and
packages it for Firefox, and with `WEB_EXT_API_KEY` and `WEB_EXT_API_SECRET` set it has Mozilla sign it.

## From another computer

The extension sends straight to your jobsearchPal, so the computer it's on has to be able to reach it.

| Your jobsearchPal | Another computer |
|---|---|
| **Desktop app** | No. The app listens only on its own computer, on purpose. Use the extension there. |
| **Server, as installed** | Not yet: it listens only on its own machine. |
| **Server, opened up** | Yes. With Docker, set `BIND` in `.env` to the server's Tailscale address (recommended) or its home-network address, then `docker compose up -d`. Without Docker, set `review.host` in `config.yaml` (or `AUTOAPPLY_HOST`) the same way and restart the service. |

Then, on the other computer, type that address into the extension (for example `http://100.64.12.7:8787`) with the
connection code. Over Tailscale the traffic is encrypted; on a plain home network at `http://` it isn't, so the
code travels in the clear inside your network.

## Use it

- **One job:** on the job's page, press **Send to Pal** (or <kbd>Alt Shift P</kbd>). Check the role, company and
  location it read, then press **Send to Pal**.
- **A list of jobs:** on a LinkedIn or Indeed search page, it lists every job on the page. Tick the ones you want and
  press **Send selected**.
- **Already applied?** A role you already applied to isn't added again; the button tells you when you applied.

It knows LinkedIn, Indeed, Glassdoor, Wellfound, Dice, ZipRecruiter, Built In and companies' own careers pages. On
anything else, it fills in what it can, or select the job text first and press it again.

Each role you send is starred. The next morning run looks for it on the company's own site and offers it to your coach.

## What it reads, and what its code can do

- **Only the page you press it on**, when you press it, in your own signed-in browser. It never browses, scrolls or
  signs in to a job site by itself, and nothing runs in the background.
- **Its code opens one door.** The connection code is a random key (`PAL_SEND_KEY` in `data/secrets.json`) that works
  only for `POST /api/send` and `POST /api/send/check`: it can add or update roles, nothing else. Anyone with the code
  can do that, so keep it to yourself. **Make a new code** on the setup page locks the old one out at once.
- **Wrong codes are limited.** Five wrong codes in a row from one computer pause it for a few minutes, like wrong
  passwords on the sign-in page. Behind a proxy or tunnel that hides visitors' addresses, everyone shares one, so a
  pause would reach you too.
- **Only the extension can call it.** A web page you visit can't send to your jobsearchPal from your browser, and
  can't use up the wrong-code tries.
- **Its permissions:** `activeTab` and `scripting` (to read the page you pressed it on), `storage` (to keep the
  connection), and access to your jobsearchPal's address, which Chrome asks you for once.

The code is in [`extension/`](../extension).
