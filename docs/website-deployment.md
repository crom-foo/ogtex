# OGTEX website and Search Console

The static site lives in `website/`. Its canonical URL is
https://crom-foo.github.io/ogtex/ . The Pages workflow publishes the site when
files under `website/` change on `main`.

In the repository's **Settings → Pages → Build and deployment**, choose
**GitHub Actions** as the source. The workflow can also be run manually from
the Actions tab. Check the deployment job for the published URL.

For Google Search Console, add a **URL prefix** property for
`https://crom-foo.github.io/ogtex/`. Use Google's HTML file or HTML tag
verification method. Place the supplied verification file in `website/`,
where the workflow copies HTML files, or add the supplied meta tag to
`website/index.html`. Deploy, verify ownership, then submit
`https://crom-foo.github.io/ogtex/sitemap.xml` in Search Console.

The viewer preview is rendered from the viewer HTML/CSS and the bundled
normal map. To regenerate it on Windows, run
`python website/generate-preview.py` with NumPy, OpenCV and Edge installed.
