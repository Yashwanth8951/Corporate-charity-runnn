# Run for Good — Corporate Charity 5K

A responsive multi-page event website with a Python standard-library backend, SQLite registration storage, and a password-protected admin page. It has no third-party Python dependencies.

## Pages

- `index.html` — home page with four local event illustrations
- `about.html` — cause and participation information
- `event.html` — event facts, schedule, and sample map
- `register.html` — registration form connected to the backend
- `admin.html` — private admin sign-in, registration list, search/filter, and CSV export

## Run it locally

1. Install Python 3.10 or newer if it is not already installed.
2. Open a terminal in this project folder.
3. Create your private admin account. The password is entered without being shown:

   ```powershell
   py init_admin.py
   ```

4. Start the website and backend:

   ```powershell
   py server.py
   ```

5. Open the public website at `http://127.0.0.1:8000`.
6. Open the admin page at `http://127.0.0.1:8000/admin.html` and sign in with the admin account you created.

Stop the local server with `Ctrl+C`. Registrations are stored in `data/registrations.sqlite3`; back up that file to keep the records. The `data/` folder is ignored by Git so personal registration records are not accidentally committed.

## Before the event is shared

- Replace the event date, venue, charity, schedule, and contact details in the HTML pages.
- Update the sample Central Park map embed in `event.html` with the confirmed venue's map embed URL.
- Replace the four illustrations in `assets/images/` with approved event photos if desired. Keep useful alt text for each image.
- Test the site on phones and desktop browsers and review the registration and admin experience with the event organizer.

## Hosting notes

This starter is intended for local development and demonstration. Before collecting real personal information on a public site, deploy it behind HTTPS, set `COOKIE_SECURE=1`, use a production-ready server and hosting setup, and make sure the organizer has an appropriate privacy notice, retention plan, and database backups. Admin accounts are created from the server command line; the website has no public account creation.
