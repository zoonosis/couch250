# Share Couch 250 on GitHub (pacman repo)

Users add one repo block to `pacman.conf` once, then install/update with
`sudo pacman -Syu` like any other package.

## Before you start

- Privacy: already checked, no personal data or secrets in the source. Keep
  `tests/rename_baseline.json` out of git (it has your username and paths) -
  `.gitignore` handles it. Never `git add -A -f`.
- Optional: replace the placeholder email in `PKGBUILD` and the copyright line
  in `LICENSE` with your own name.

## 1. Create the git repo and push it

```sh
git init -b main
git config user.name  "Your Name"
git config user.email "you@users.noreply.github.com"
git add -A
git status --short        # no backup/, pkg/, *.pkg.tar.zst, rename_baseline.json
git commit -m "Couch 250 0.2.0"
```

Create the repo at https://github.com/new (name `couch250`, Public, do not add
README/license), then:

```sh
git remote add origin git@github.com:<your-user>/couch250.git
git push -u origin main
```

## 2. Build and publish the pacman repo

```sh
makepkg -f
mkdir -p docs/x86_64
cp couch250-*.pkg.tar.zst docs/x86_64/
cd docs/x86_64
repo-add --remove couch250.db.tar.gz couch250-*.pkg.tar.zst
rm -f couch250.db couch250.files
cp couch250.db.tar.gz couch250.db
cp couch250.files.tar.gz couch250.files
cd -
touch docs/.nojekyll
```

Add this line at the end of `.gitignore` (the repo packages must be tracked):

```gitignore
!docs/x86_64/*.pkg.tar.zst
```

```sh
git add docs .gitignore
git commit -m "Publish pacman repository"
git push
```

## 3. Turn on GitHub Pages

GitHub -> Settings -> Pages -> "Deploy from a branch" -> Branch `main`,
folder `/docs` -> Save.

Your repo URL: `https://<your-user>.github.io/couch250/x86_64`

## 4. Tell users (put this in the README)

Add to `/etc/pacman.conf`:

```ini
[couch250]
SigLevel = Optional TrustAll
Server = https://<your-user>.github.io/couch250/x86_64
```

Then:

```sh
sudo pacman -Syu couch250   # first install
sudo pacman -Syu           # updates from now on
```

## 5. Releasing a new version

1. Bump `pkgver`/`pkgrel` in `PKGBUILD`.
2. Repeat step 2 (build, copy the new `.pkg.tar.zst`, `repo-add`, copy the db).
3. Commit and push:

```sh
git add PKGBUILD docs
git commit -m "couch250 0.2.1"
git push
```

## Notes

- Signing and automatic builds can be added later - ask if you want the GPG or
  GitHub Actions version.
- Test from another machine: `sudo pacman -Syu couch250`.
