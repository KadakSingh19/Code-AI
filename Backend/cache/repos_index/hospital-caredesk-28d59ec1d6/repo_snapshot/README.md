# 🏥 Hospital Management System

A full-stack Hospital Management System that allows doctors to securely manage patients and their medical records. The application uses JWT authentication to protect all patient and record-related operations.

---

## 🚀 Features

### Authentication
- Doctor Registration
- Doctor Login
- JWT Authentication
- Password Hashing using bcrypt
- Protected Routes

### Patient Management
- Add Patient
- Search Patients by Name
- View All Patients
- Update Patient Details
- Delete Patient

### Medical Records
- Add Medical Records
- View Patient Medical History
- Update Medical Records
- Delete Medical Records

---

## 🛠 Tech Stack

### Frontend
- HTML
- CSS
- JavaScript

### Backend
- Node.js
- Express.js

### Database
- MongoDB
- Mongoose

### Authentication
- JWT (JSON Web Token)
- bcrypt

### API Testing
- Postman

---

## 📂 Project Structure

```
Hospital-Management-System/
│
├── backend/
│   ├── config/
│   ├── controllers/
│   ├── middleware/
│   ├── models/
│   ├── routes/
│   ├── .env
│   ├── server.js
│   └── package.json
│
└── frontend/
    ├── index.html
    ├── style.css
    └── script.js
```

---

## ⚙️ Installation

### Clone Repository

```bash
git clone 
```

### Backend

```bash
cd backend

npm install
```

Create a `.env` file.

```env
PORT=5000
MONGO_URI=mongodb://127.0.0.1:27017/patient
JWT_SECRET=your_secret_key
```

Run the server.

```bash
npm run dev
```

---

## API Endpoints

### Authentication

| Method | Endpoint | Description |
|---------|----------|-------------|
| POST | /api/auth/register | Register Doctor |
| POST | /api/auth/login | Doctor Login |

---

### Patients

| Method | Endpoint | Description |
|---------|----------|-------------|
| POST | /api/patients | Create Patient |
| GET | /api/patients | Get/Search Patients |
| GET | /api/patients/:id | Get Patient |
| PUT | /api/patients/:id | Update Patient |
| DELETE | /api/patients/:id | Delete Patient |

---

### Medical Records

| Method | Endpoint | Description |
|---------|----------|-------------|
| POST | /api/records/:patientId | Add Medical Record |
| GET | /api/records/:patientId | Get Patient Records |
| PUT | /api/records/:recordId | Update Medical Record |
| DELETE | /api/records/:recordId | Delete Medical Record |

---

## Database Schema

### Doctor

- Hospital Name
- Doctor Name
- Email
- Password

### Patient

- Doctor ID
- Name
- Phone Number
- Age
- Gender

### Medical Record

- Patient ID
- Doctor ID
- Date
- Reason
- Diagnosis
- Medicines
- Notes

---

## Security Features

- JWT Authentication
- Password Hashing
- Protected API Routes
- Doctor-specific Patient Access
- Doctor-specific Medical Record Access

---

## Future Improvements

- Appointment Scheduling
- Patient Profile Images
- Prescription PDF Export
- Dashboard Analytics
- Multiple Doctor Roles
- Admin Panel
- Cloud Image Uploads
- Email Notifications

---

## Author

**Kanva Patel**
