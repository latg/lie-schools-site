# Сайт школ-конференций "Алгебры Ли, алгебраические группы и теория инвариантов"

## Build

Use Hugo **0.59.1** and `rsync`. Run commands from the repository root.

```sh
sh build.sh
```

This builds `public/` with the existing local photo links and photo files.
Plain `hugo` also keeps the existing local-photo behavior.

To serve photos from an external bucket:

```sh
HUGO_PARAMS_PHOTOBASEURL=https://your-bucket.s3.cloud.ru sh build.sh
```

The URL selects the external mode. Pages marked `photo = true` use it for
photos, thumbnails, and group photographs. The bucket must mirror the paths
under `static/`, including years, letter case, spaces, and filenames. For
example, `static/2009/Photos/1.jpg` must be available at
`https://your-bucket.s3.cloud.ru/2009/Photos/1.jpg`. A trailing slash on the
base URL is optional. Existing links to external albums stay unchanged.

The wrapper stages static files without gallery photos in external mode, so
Hugo does not copy the large originals into `public/`. Gallery
HTML, logos, posters, styles, and other site files remain. Source photos stay
in the repository. Switching back to the default build restores the local
images, including when reusing the same output directory.

Use the environment variable above to select external mode for `build.sh`;
the empty `params.photoBaseURL` in `config.toml` is the default.

## GitHub Pages

Before deploying, upload the photo files to the public bucket and set the
repository Actions variable **`PHOTO_BASE_URL`** to its public HTTPS URL.
Choose **Settings → Pages → Source → GitHub Actions**. If using
`lie-school.ru`, configure that custom domain and its DNS in Pages settings.

The `Publish to GitHub Pages` workflow runs on pushes to `main` or manually.
Allow `main` in the `github-pages` environment's deployment rules.
The workflow builds without the photo files and publishes `public/`. It uses
the URL from Pages settings and adjusts root-relative site links during
the build. It stops with an error if `PHOTO_BASE_URL` is missing. The workflow
does not upload photos to Cloud.ru.

## Cloud.ru photo synchronization

`Sync changed gallery photos` runs independently on pushes to `main`. It
applies gallery additions, modifications, and deletions between the push's
before and after commits. A failed sync makes that workflow fail, but does
not prevent Pages deployment. Review its Actions log for the failed operation.
The next push only applies its own changes.

Run `Reconcile gallery photos` manually on `main` to compare the entire
gallery with the bucket, upload missing or changed files, and delete remote
gallery files absent from the repository. Other bucket objects are untouched.
Do not run reconciliation concurrently with a push that changes photos.

Both workflows need repository Actions secrets `CLOUDRU_KEY_ID` and
`CLOUDRU_KEY_SECRET`. They preserve paths under `static/`, use the
`bucket-lie-media` bucket and `STANDARD` storage, and use the same gallery
selection as `build.sh`. When changing gallery selection, update both.

The previous VPS deployment workflow has been retired.

## Check

With Hugo 0.59.1 on `PATH`:

```sh
python3 -m unittest discover -s tests
```

The checks build temporary copies using the real content and asset paths,
with tiny placeholder assets. They verify local and external links, gallery
pages, photo exclusion, and switching back to a local build.


