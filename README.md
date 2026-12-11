# 🎓 Scholyx — Scholarship Information and Eligibility Checker

A web-based platform designed to help students discover scholarship opportunities and check their eligibility based on academic performance, family income, category, course, and other scholarship requirements.

## 📌 About the Project

Finding suitable scholarships can be challenging because eligibility criteria vary across scholarship providers. Scholyx aims to provide a centralized platform where students can explore scholarship opportunities, understand eligibility requirements, and determine whether they qualify based on their profiles.

## ✨ Key Features

- 🔍 Browse and search available scholarships
- 🎯 Check scholarship eligibility based on student profiles
- 📋 View scholarship eligibility criteria
- 💰 View scholarship benefits and amounts
- 📅 Track application deadlines
- 📄 View required documents
- 🔖 Save relevant scholarships
- 📧 Email verification during registration
- 🔄 Resend verification emails
- ✉️ Re-verification when a student changes their email address
- ⏰ Automated scholarship deadline reminder emails
- 🔔 Prevent duplicate deadline reminders

## 🛠️ Technology Stack

### Frontend

- React.js
- Vite

### Backend

- Python
- Django
- Django REST Framework

### Database

- MySQL

### Development Tools

- Git and GitHub
- Visual Studio Code
- Postman

## 📂 Project Structure

```text
Scholyx/
├── backend/
│   ├── config/
│   ├── accounts/
│   ├── scholarships/
│   ├── applications/
│   ├── eligibility/
│   ├── templates/
│   ├── manage.py
│   ├── requirements.txt
│   └── .env
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── package.json
│   └── vite.config.js
├── .gitignore
└── README.md
```

## 🚀 Getting Started

### Prerequisites

Ensure the following tools are installed:

- Python
- Node.js and npm
- MySQL
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/Madhurashastry14/Scholyx.git
cd Scholyx
```

### 2. Backend Setup

Navigate to the backend directory:

```bash
cd backend
python -m venv venv
```

Activate the virtual environment.

**Windows (PowerShell):**

```powershell
.\venv\Scripts\Activate.ps1
```

Install the Python dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file inside the `backend` directory and configure your local MySQL credentials:

```env
DB_NAME=scholyx
DB_USER=your_mysql_username
DB_PASSWORD=your_mysql_password
DB_HOST=localhost
DB_PORT=3306
```

Create the `scholyx` database in MySQL if it does not already exist.

Run the database migrations:

```bash
python manage.py migrate
```

Start the Django development server:

```bash
python manage.py runserver
```

The backend will be available at `http://127.0.0.1:8000/`.

### 3. Frontend Setup

Open a new terminal and navigate to the frontend directory from the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open the local URL displayed in the terminal, usually `http://localhost:5173/`.

## 📧 Email Verification

Scholyx provides an email verification mechanism to verify student email addresses.

Features include:

- A verification email is sent after student registration.
- Verification links are time-limited and expire after 24 hours.
- Students can request another verification email.
- Invalid, expired, and already-used verification links are handled.
- Changing an email address resets its verification status.
- A new verification email is sent after an email address is changed.
- Email verification status is available through the student profile API.

### Gmail SMTP Configuration

Configure the following environment variables in the backend `.env` file:

```env
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your_gmail_address
EMAIL_HOST_PASSWORD=your_gmail_app_password
DEFAULT_FROM_EMAIL=your_gmail_address
FRONTEND_URL=http://localhost:5173
```

Use a Gmail App Password for SMTP authentication. Do not expose your credentials or commit the `.env` file to GitHub.

## ⏰ Automated Scholarship Deadline Reminders

Scholyx includes an automated reminder system that notifies students about upcoming scholarship deadlines.

### Reminder Eligibility

A reminder is sent only when:

- The student's email address is verified.
- The student has marked the scholarship as `INTERESTED`.
- The scholarship status is `ACTIVE`.
- The scholarship deadline is exactly two days away.
- The student has a valid email address.

### Reminder Email Details

The reminder email includes:

- Student name
- Scholarship name
- Scholarship provider
- Scholarship amount
- Application deadline
- Remaining days
- Scholarship details link
- Official application link, when available

### Duplicate Prevention

A database record is maintained for each student, scholarship, and deadline combination to prevent duplicate reminders.

Reminder attempts and email errors are also recorded.

### Running the Reminder Command Manually

Navigate to the backend directory and activate the virtual environment.

Run:

```bash
python manage.py send_scholarship_deadline_reminders
```

### Daily Automatic Scheduling

The reminder command can be scheduled to execute daily using Windows Task Scheduler.

Configure the following:

| Setting | Value |
|---|---|
| Program | Python virtual environment executable |
| Arguments | `manage.py send_scholarship_deadline_reminders` |
| Start in | Backend project directory |
| Frequency | Daily |
| Time | 8:00 AM |

The scheduler must be configured on the machine hosting the backend, and the machine must be available for the scheduled execution.

## 🚧 Project Status

**Currently under development.**

## 👥 Team

- Akanksha
- G Madhura Shastry
- Muralikrishna D
- Niveditha Marcopolo Totar

This project is being developed as a college mini project.

---