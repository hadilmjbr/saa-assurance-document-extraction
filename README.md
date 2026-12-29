# SAA Assurance – OCR Document Extraction Platform

A web application that reads photos of **Algerian vehicle registration cards** (*carte grise*) and
**driving licences** (*permis de conduire*). It extracts the useful fields with OCR (French and Arabic)
and shows them in a form for a person to check. The checked data is stored in a central **PostgreSQL**
database and can be exported as CSV files that follow the insurer's reference tables (ASSURÉ / VÉHICULE).

Built as an end-of-studies project for **SAA (Société Nationale d'Assurance)**. The user interface is in French.

![Verification screen](docs/captures/verification.png)

## Features

- **OCR extraction**:
  - imports JPG, JPEG and PNG files, or a photo taken with the phone camera;
  - phone photos are handled: the document is located in the photo, cropped and its perspective
    corrected (OpenCV), with safety checks so that already-cropped images are left untouched;
  - preprocessing with OpenCV;
  - text reading with EasyOCR (French and Arabic), and PaddleOCR for targeted re-reading of Arabic place names;
  - fields are located by their printed labels, not fixed coordinates. Each value is then checked
    (plate format, 17-character VIN, dates, 18-digit NIN, Algerian communes list…).
- **Human in the loop**:
  - every field is tagged *Lu* (read), *À vérifier* (uncertain), *Non trouvé* or *À saisir*;
  - nothing is invented: an ambiguous value is kept as read, for manual review;
  - a document of the wrong type is rejected.
- **Arabic to Latin**: place names are matched against the official list of 1,541 communes and
  58 wilayas. Common words (professions, address terms) are translated, and everything else is
  transliterated and flagged for review. The **wilaya** is filled in automatically from the town
  (when a town name exists in several wilayas, the possible ones are offered for the user to choose).
- **Quick input**: yes/no fields are two checkboxes, fields with a short fixed list of values
  (fuel type, sex, licence categories) are one-click buttons.
- **Multi-user**:
  - one account per employee, with two roles (administrator / employee);
  - permissions are checked on the server;
  - concurrent edits are detected (optimistic locking), and duplicate plates or licence numbers are refused;
  - can be used from desktop, laptop, Android and iPhone browsers (responsive layout), with nothing
    to install on the devices.
- **Configurable forms**: administrators (or authorised employees) can add, rename, hide or restore
  fields directly in the forms. No data is ever deleted.
- **Exports**:
  - `assures.csv` and `vehicules.csv`, or both in one ZIP;
  - exact column order of the reference tables, with custom fields in extra `[Champ perso]` columns;
  - UTF-8 with BOM and `;` separator, so Excel opens them directly. Leading zeros and long numbers are preserved.
- **Password reset by e-mail**:
  - single-use link that expires after 30 minutes; only its SHA-256 hash is stored;
  - rate limits against abuse; the company's own SMTP server is configurable;
  - passwords are stored hashed with scrypt.

## Architecture

```
Browser (React 19 + Vite)  ──HTTP──►  Flask 3 API served by Waitress  ──►  PostgreSQL 16
                                          │
                                          ├─ OpenCV preprocessing
                                          ├─ EasyOCR (fr, ar+en)  – one analysis at a time
                                          └─ PaddleOCR (separate process) – Arabic place names
```

| Path | Purpose |
|---|---|
| `backend/app.py` | Flask API, security headers, Waitress server |
| `backend/ocr.py`, `backend/lecteur_paddle.py` | Image preprocessing and OCR |
| `backend/recadrage.py` | Finds, crops and straightens the document in a phone photo |
| `backend/extraction_carte_grise.py`, `backend/extraction_permis.py` | Field extraction rules |
| `backend/controle_document.py` | Rejects documents of the wrong type |
| `backend/base_donnees.py`, `backend/schema.sql` | Database schema (additive only) and storage |
| `backend/auth.py`, `backend/mot_de_passe_oublie.py` | Accounts, sessions, rate limiting, password reset |
| `backend/champs_personnalises.py` | Custom form fields |
| `backend/tables_reference.py` | ASSURÉ / VÉHICULE CSV and ZIP exports |
| `backend/creer_admin.py`, `backend/sauvegarde.py`, `backend/verifier_installation.py` | Admin tools |
| `frontend/src/` | React user interface |
| `images_test/` | **Fictitious** sample documents and expected values |

## Quick start (Windows)

Requirements: Windows 10/11 64-bit, **Python 3.9** (64-bit), **PostgreSQL 14+**, **Node.js 20+**
(only needed to build the interface), about 4 GB of free disk space and 8 GB of RAM.

```bat
git clone https://github.com/hadilmjbr/saa-assurance-document-extraction.git
cd saa-assurance-document-extraction
installer.bat          :: creates venv, installs dependencies, builds the UI, creates .env,
                       :: creates the database tables, downloads the OCR models, creates the first admin
lancer_serveur.bat     :: starts the server for the whole network
```

Then open `http://<server-ip>:5000` from any device on the network.

All settings live in `.env` (database, network address, SMTP, limits): see [`.env.example`](.env.example).
The full procedure, in French, is in [docs/GUIDE_INSTALLATION.md](docs/GUIDE_INSTALLATION.md). It covers
network access, HTTPS, e-mail, backups and updates.

Manual installation:

```bat
py -3.9 -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env            &:: then edit it
cd frontend && npm ci && npm run build && cd ..
venv\Scripts\python.exe backend\verifier_installation.py --modeles
venv\Scripts\python.exe backend\creer_admin.py
venv\Scripts\python.exe backend\app.py --sans-navigateur
```

## Administration

| Task | Command |
|---|---|
| Check the installation (and send a test e-mail) | `venv\Scripts\python.exe backend\verifier_installation.py --email you@company.dz` |
| Create an administrator / recover access | `creer_admin.bat` |
| Back up the database | `sauvegarder_base.bat` (writes `sauvegardes\saa_ocr_<date>.dump`) |
| Restore a backup | `restaurer_base.bat path\to\file.dump` |
| Measure extraction quality on the sample images | `venv\Scripts\python.exe backend\tester_extraction.py` |

## Security notes

- No secret is stored in the source code. Database and SMTP passwords and the session key come from
  `.env`, which is git-ignored.
- The first administrator can only be created from the server itself (or with `creer_admin.py`), never
  from another device on the network.
- Sessions use HttpOnly, SameSite cookies, and the *Secure* flag can be enabled when the site is served
  over HTTPS. A password change closes the other sessions of that account.
- Login is blocked for 15 minutes after 5 failures for an e-mail address or 20 failures from one IP address.
  The password-reset form is limited to 3 requests per address and 10 per IP address per hour.
- Uploaded images are checked by their content (JPEG/PNG signatures) and kept in memory only.
  They are never written to disk.

## Limitations

- OCR quality depends on the photo: flat, front-facing, well lit, filling the frame.
- CPU-only processing takes about 10–30 s for a licence and 40–60 s for a registration card.
  Analyses run one at a time; everything else (forms, exports) stays responsive meanwhile.
- Handwritten or very small Arabic text is often misread and is flagged *À vérifier*.

## Documentation

- [docs/GUIDE_INSTALLATION.md](docs/GUIDE_INSTALLATION.md): installation and administration guide (French)
- [docs/GUIDE_UTILISATEUR.md](docs/GUIDE_UTILISATEUR.md): user guide for employees (French)
- [docs/DOCUMENTATION_TECHNIQUE.md](docs/DOCUMENTATION_TECHNIQUE.md): field mappings, extraction principles,
  export format (French)

## Privacy

This repository contains **no real personal data**. The sample documents in `images_test/` and the
screenshots in `docs/captures/` are fictitious.

## License

Academic project. All rights reserved by the author unless otherwise agreed with SAA.
