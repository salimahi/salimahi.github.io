# salimahismail.com

A plain HTML/CSS site for GitHub Pages. No monthly fee, nothing to install besides Python.

- `content/` is what you edit: one file per post, film, project or role.
- `tools/build.py` turns `content/` into the website in `docs/`.
- `docs/` is what GitHub Pages serves. Do not edit its HTML by hand; it gets rebuilt.
  Styles (`docs/assets/css/`) and scripts (`docs/assets/js/`) are edited there directly.

## Build and preview (Windows)

    py tools/build.py
    py tools/check.py
    py -m http.server -d docs

Then open http://localhost:8000. `check.py` lists any broken links.

## Publish a post (no Claude needed)

Write it in Word (from Google Docs: File > Download > Microsoft Word). In PowerShell, in this folder:

    .\publish "C:\path\to\My post.docx"

Or drag the file onto `publish.cmd`. It asks for the title, categories, summary and go-live time, opens a
preview, and pushes only if you type `y`.

| To | Run |
|---|---|
| Fix a post you wrote in Word | publish the file again with the same title, and confirm replacing |
| Fix a typo, or any older post | `.\publish edit my-post-name` |
| Change its web address | `.\publish rename old-name new-name` (the old address forwards to the new one) |
| Take a post down | `.\publish remove my-post-name` |

`my-post-name` is the end of the post's web address.

- **Scheduling:** enter `2027-01-09` (9:00 am) or `2027-01-09 14:30`. GitHub checks every hour, so the post
  appears within about an hour after that, sometimes later. The text is visible in the repository before then.
- GitHub turns off timed jobs after 60 days with no repository activity, and emails you first.
- **It won't run with unfinished changes** in `content/`, `docs/` or `tools/`. Commit them first.
- Tables, footnotes, text boxes and cropped pictures are refused, so nothing gets silently lost.
- Photos are published as they are in the file, so shrink large ones first.

## Adding things

Or ask Claude Code, for example "add a post called ... with this text".
Each file starts with one line of details, followed by plain HTML. Put images in `docs/assets/img/`.

**Post** (`content/read/my-title.html`); the date is milliseconds since 1970:

    <!--meta {"title": "My title", "date": 1798761600000, "categories": ["health"], "excerpt": "One line.", "image": "/assets/img/my-image.jpg"}-->
    <p>First paragraph.</p>

Add `"script": "Script"` (or `"Spec script"`) to list it under Scripts. If the script lives at a different
address or has a different name from the post, add `"script_url"` and `"script_title"`.

| To add a | Put a file in | Extra details |
|---|---|---|
| Film or video | `content/watch/` | `image` is the thumbnail |
| Current project | `content/current-projects/` | `card`, `short`, `order`, optional `link` |
| Past role | `content/work-experience/` | `org`, `rows` (list of role and dates) |
| Service card | `content/services.json` | name and one sentence |

Podcasts are listed by name in `build_media` in `tools/build.py`.

## Contact form

Sends through EmailJS: service `service_ushj1og`, template `template_0sna4pq`.
The template uses `{{from_name}}`, `{{from_email}}` and `{{message}}`; set Reply To to `{{from_email}}`.
If sending fails with "Invalid grant", reconnect Gmail under Email Services in EmailJS.

## Put it on GitHub

1. Create a **public** repository (free Pages needs public).
2. Push this folder to it. Everything in `content/` will be public.
3. Repository **Settings > Pages**: Source "Deploy from a branch", branch `main`, folder `/docs`.
4. Same page, **Custom domain**: `salimahismail.com` (`www` forwards to it).
5. Recommended: verify `salimahismail.com` under your account's **Settings > Pages > Add a domain**.

## Cloudflare DNS

Delete the old Squarespace records: the `A` records `198.185.159.144`, `198.185.159.145`, `198.49.23.144`,
`198.49.23.145`, the `www` CNAME to `ext-cust.squarespace.com`, and any Squarespace verification CNAME.
**Leave MX and TXT records alone** (those run email). Then add, all **DNS only** (grey cloud):

| Type | Name | Content |
|---|---|---|
| CNAME | www | salimahi.github.io |
| A | @ | 185.199.108.153 |
| A | @ | 185.199.109.153 |
| A | @ | 185.199.110.153 |
| A | @ | 185.199.111.153 |
| AAAA | @ | 2606:50c0:8000::153 |
| AAAA | @ | 2606:50c0:8001::153 |
| AAAA | @ | 2606:50c0:8002::153 |
| AAAA | @ | 2606:50c0:8003::153 |

When the domain check passes in Settings > Pages, tick **Enforce HTTPS**.

## Cancel Squarespace last

Only after the new site loads at salimahismail.com, images and audio work, and the contact form
delivers a test message. First take Squarespace's own backup: **Settings > Import & Export > Export**.

Podcast audio plays from Google Drive, so keep those files shared.
