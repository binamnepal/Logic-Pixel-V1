NEW ADMIN LOOK (django-unfold)

Copy every file in this zip over the same path in C:\Project\Logic-Pixel-V1\
(keep the folder structure). NEW files: config/dashboard.py, templates/admin/index.html,
scheduler/admin.py. The rest replace your existing files.

Then (PowerShell, venv active):
  Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
  pip install django-unfold
  python manage.py runserver        -> http://127.0.0.1:8000/admin/
  python manage.py test             -> 43 tests should pass

Deploy: git add . ; git commit ; git push.  Render runs build.sh (installs django-unfold, collectstatic).
No migration needed.
