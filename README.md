# MedLock
A Secure Blockchain-Backed Medical Record Management System with AES Encryption and Intelligent Report Processing

MedLock is a web platform where patients keep their medical records in one place and decide who can see them. Files are encrypted before they are stored, a fingerprint of every report is written to the Ethereum Sepolia blockchain so tampering can be detected, and lab reports and handwritten prescriptions are read automatically into structured data.

This is a final year project at FAST-NUCES Islamabad. It runs on a test blockchain and is not intended for real patient data.

## Table of Contents
1. [What MedLock Does](#what-medlock-does)
2. [Features](#features)
3. [How It Works](#how-it-works)
4. [Tech Stack](#tech-stack)
5. [Project Structure](#project-structure)
6. [Getting Started](#getting-started)
7. [Configuration](#configuration)
8. [Running the Tests](#running-the-tests)
9. [Handwritten Prescription Recognition](#handwritten-prescription-recognition)
10. [Deployment](#deployment)
11. [Security Notes](#security-notes)
12. [Team](#team)

## What MedLock Does
Medical records are usually scattered across labs, clinics and paper files, and the person they belong to has little control over them. MedLock fixes this in three ways:

- **The patient is in control.** Doctors must request access, and the patient approves, denies or revokes it.
- **Records are private and provable.** Every file is encrypted, and its fingerprint is recorded on the blockchain, so anyone can check later that a report was not changed.
- **Reports become usable data.** Lab values are extracted, checked against normal ranges and shown as trends over time.

## Features

**Patients**
- Upload lab reports, prescriptions and other documents
- Review and correct values extracted from a report
- Health trends charts and plain language summaries of lab results
- Approve, deny or revoke doctor access requests
- Approve or reject reports uploaded by a medical center
- Verify the integrity of any report against the blockchain

**Doctors**
- Registration verified through a medical center affiliation or an administrator licence review
- Request access to a patient and view approved reports
- Discuss a report with the patient in an encrypted thread
- Emergency access for verified hospital doctors, with notification to the patient and review afterwards

**Medical centers**
- Registration approved by an administrator after licence review
- Upload reports and imaging studies for a patient, held until the patient consents
- Manage affiliated doctors

**Administrators**
- Approve medical centers and verify doctors
- Review emergency access use
- Audit log of sensitive actions and user management

**Platform**
- AES-256-GCM encryption of every uploaded file, certificate, CNIC image and message
- SHA-256 fingerprints and Ethereum Sepolia logging for uploads, deletions and emergency views
- Three step integrity verification of any report
- OCR for printed reports and a separate pipeline for handwritten prescriptions
- DICOM imaging upload, background processing and a browser slice viewer
- JWT authentication, role based access control, email verification, account lockout, token revocation and rate limiting
- Email notifications and a background job loop that retries blockchain writes

## How It Works

```mermaid
flowchart LR
    U[User browser<br/>React app] -->|HTTPS, JWT| API[FastAPI backend]
    API --> DB[(Supabase PostgreSQL<br/>records and audit log)]
    API --> ST[(Supabase Storage<br/>encrypted files only)]
    API -->|fingerprint only| BC[Ethereum Sepolia<br/>MedLock.sol]
    API --> OCR[OCR and recognition<br/>Tesseract, prescription models]
    API --> MAIL[SMTP email]
```

**When a report is uploaded**
1. The backend checks the file type and size, and rejects duplicates.
2. It computes the SHA-256 fingerprint of the original file.
3. It encrypts the file with AES-256-GCM using a fresh random nonce and stores only the ciphertext.
4. It saves the record, then sends the fingerprint, the report id and the event name to the `MedLock.sol` contract. If the chain is slow or down, the upload still succeeds and a background job retries.
5. The report is read in the background and the patient confirms the extracted values.

**When a report is verified**
1. The stored file is decrypted, and the GCM tag must verify. Its SHA-256 must match the saved fingerprint.
2. The `RecordLogged` event is read from the blockchain transaction, and the on chain fingerprint must match.
3. The event must come from the MedLock contract and from MedLock's wallet.

If all three pass, the report is verified. The blockchain never holds medical data, only fingerprints.

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite, Tailwind CSS, React Router, Recharts, Axios, Lucide icons |
| Backend | Python, FastAPI, Uvicorn, SQLAlchemy, Alembic, Pydantic |
| Database and storage | Supabase (PostgreSQL and object storage) |
| Encryption | PyCryptodome (AES-256-GCM), SHA-256, bcrypt |
| Authentication | JWT (HS256) with python-jose and passlib |
| Blockchain | Solidity 0.8, web3.py, Ethereum Sepolia testnet |
| OCR and documents | Tesseract, Poppler, OpenCV, pdfplumber, pdf2image |
| Imaging | pydicom with pylibjpeg decoders |
| Handwriting | YOLO11s detector, TrOCR reader, Urdu dosage classifier (PyTorch) |
| Email | SMTP |
| Rate limiting | slowapi |
| Testing | pytest, httpx |

## Project Structure

```
MedLock/
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI app and middleware
│   │   ├── config.py          settings read from .env
│   │   ├── routers/           API endpoints by area (auth, reports, doctor, emergency, imaging, ...)
│   │   ├── services/          business logic (encryption, blockchain, OCR, DICOM, consent, ...)
│   │   ├── models/            SQLAlchemy models
│   │   ├── schemas/           request and response schemas
│   │   ├── dependencies/      authentication and role checks
│   │   └── contracts/         MedLock.sol smart contract
│   ├── alembic/               database migrations
│   ├── scripts/               contract deployment and extraction evaluation tools
│   ├── gold/                  gold set of real lab reports for measuring extraction accuracy
│   ├── tests/                 automated tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── pages/             patient, doctor, mc (medical center) and admin pages
│       ├── layouts/           one layout per role
│       ├── api/               Axios client and API calls
│       ├── components/        shared UI components
│       └── context/           authentication state
└── experiments/
    └── rx_ocr/                handwritten prescription models: data prep, training, evaluation
```

## Getting Started

### Prerequisites
- Python 3.11
- Node.js 20 or newer
- A Supabase project (database and a storage bucket named `medical-reports`)
- An Ethereum Sepolia RPC URL (for example from Infura) and a wallet with free Sepolia test ether
- Tesseract OCR and Poppler installed on your machine
- An SMTP account for email (for example a Gmail app password)

### 1. Clone the repository
```bash
git clone https://github.com/Quttoshi/MedLock.git
cd MedLock
```

### 2. Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in your own values, see Configuration
alembic upgrade head        # create the database tables
uvicorn app.main:app --reload
```
The API runs at `http://localhost:8000`, and the interactive API documentation is at `http://localhost:8000/docs`.

### 3. Deploy the smart contract (once)
Make sure `WEB3_PROVIDER_URL` and `ETHEREUM_PRIVATE_KEY` are set in `.env`, and the wallet has Sepolia test ether. Then, from the `backend` folder:
```bash
pip install py-solc-x
python scripts/deploy_contract.py
```
Copy the printed contract address into `.env` as `ETHEREUM_CONTRACT_ADDRESS`.

### 4. Frontend
```bash
cd frontend
npm install
npm run dev
```
The app runs at `http://localhost:5173`. The backend address is set in `frontend/src/api/axios.js`.

### 5. Create the first administrator
Administrator registration is protected by `ADMIN_SECRET` in `.env`. Choose a strong value before you start, and never commit it.

## Configuration
All backend settings live in `backend/.env`. Copy `backend/.env.example` and fill in your own values.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string from Supabase |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | Supabase project address and service key, used for encrypted file storage |
| `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES` | Signing secret and settings for login tokens |
| `AES_SECRET_KEY` | Master secret the file encryption key is derived from |
| `WEB3_PROVIDER_URL` | Ethereum Sepolia RPC address |
| `ETHEREUM_PRIVATE_KEY` | Private key of the wallet that writes audit events |
| `ETHEREUM_CONTRACT_ADDRESS` | Address of the deployed `MedLock.sol` contract |
| `TESSERACT_CMD`, `POPPLER_PATH` | Paths to Tesseract and Poppler (needed on Windows) |
| `ADMIN_SECRET` | Secret required to register an administrator |
| `MAIL_*` | SMTP settings for confirmation and notification emails |
| `FRONTEND_URL` | Address of the frontend, used in confirmation emails |

Never commit the `.env` file. The secrets in it protect user data, and a leaked `AES_SECRET_KEY` or wallet key must be replaced immediately.

## Running the Tests
```bash
cd backend
pytest
```
The tests check MedLock's own logic with test doubles for storage, blockchain and email, so they run without network access. They cover encryption, integrity verification, blockchain retry behaviour, authentication, consent and emergency access rules, OCR and lab result extraction, health analysis, DICOM handling and more.

To measure how well lab reports are read, add reports and their answers to `backend/gold/` (see the README there, and remove personal details first) and run:
```bash
python scripts/evaluate_extraction.py
```

## Handwritten Prescription Recognition
Handwritten Pakistani prescriptions are read by three models trained by the team, so images never leave MedLock:

1. A **YOLO11s detector** finds medicine names, doses and other text on the page.
2. A **TrOCR reader** reads the English text.
3. An **Urdu dosage classifier** turns each Urdu dose into its meaning, such as morning, night or after meals.

Medicine names are then matched to a drug list, anything uncertain is flagged, and the patient confirms the result.

The training, evaluation and pipeline code is in [`experiments/rx_ocr`](experiments/rx_ocr), and its README explains each step. Integration into the backend is in progress.

**Dataset licence:** the models use the BHCP-DOC dataset, which is for academic, non commercial use only and must not be redistributed. The dataset, prepared data and trained model weights are never committed to this repository.

## Deployment
MedLock is deployed in three parts:
- The **React frontend** is built with Vite and served over HTTPS by Vercel.
- The **FastAPI backend** runs in Docker containers on an Amazon Web Services EC2 server, behind a Caddy web server that provides HTTPS.
- The **PostgreSQL database and encrypted file storage** are provided by Supabase.

For a deployment, set the frontend's API address at build time, set the backend's allowed origins and `FRONTEND_URL` to the frontend address, apply `alembic upgrade head` before starting a new backend version, and keep all secrets in a protected environment file on the server.

## Security Notes
- Files are encrypted with AES-256-GCM and a fresh random nonce per file. The authentication tag makes any change to a stored file detectable.
- Only SHA-256 fingerprints go on the blockchain. No medical data is ever written to the chain.
- Passwords are hashed with bcrypt, and logins use signed JWT tokens that can be revoked.
- Access to a patient's records needs the patient's approval, or a time limited, logged and reviewed emergency access.
- The blockchain runs on the Sepolia test network, and the project has not been tested under real load or with real patient data.

## Team
| Name | Roll number |
|---|---|
| Shehbaz Karim | 21I-2525 |
| Shabo Kiran | 21I-2579 |
| Abyaz Israr | 22I-2056 |

**Supervisor:** Muhammad Almas Khan
FAST National University of Computer and Emerging Sciences, Islamabad
