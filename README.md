# Bug Tracker Lite

A lightweight bug-tracking application built using FastAPI, Python, SQLAlchemy, Supabase PostgreSQL, and Supabase Authentication.

Bug Tracker Lite helps teams report, track, assign, and manage software bugs through a simple web interface.

## Features

- User registration and login
- Secure authentication using Supabase Auth
- Create and report bugs
- View and search reported bugs
- Filter bugs by status and priority
- Assign bugs to developers
- Update bug status
- Set bug severity and priority
- Add comments to bugs
- View bug activity history
- Dashboard statistics
- Role-based access control
- Admin-only bug deletion

## Technology Stack

**Backend**
- Python
- FastAPI
- SQLAlchemy

**Database and Authentication**
- Supabase PostgreSQL
- Supabase Auth

**Frontend**
- HTML
- CSS
- JavaScript

**Testing**
- pytest

## User Roles

The application supports three user roles:

| Role | Permissions |
|---|---|
| REPORTER | View bugs and add comments |
| DEVELOPER | Update bug details and status |
| ADMIN | Manage bugs and permanently delete bugs |

Permissions are enforced by the backend.

## Project Structure

```text
bug-tracker-lite/
│
├── app/
│   ├── main.py
│   ├── auth.py
│   ├── auth_routes.py
│   ├── database.py
│   ├── models.py
│   └── schemas.py
│
├── tests/
│
├── index.html
├── .env
├── .env.example
├── .gitignore
└── README.md
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone <YOUR_REPOSITORY_URL>
cd bug-tracker-lite
```

### 2. Create a virtual environment

**Windows:**

```bash
python -m venv .venv
.venv\Scripts\activate
```

**macOS/Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install fastapi uvicorn sqlalchemy psycopg2-binary python-dotenv supabase email-validator pytest
```

If your application uses Psycopg 3, also install:

```bash
pip install "psycopg[binary]"
```

### 4. Configure environment variables

Create a `.env` file using `.env.example` as a template.

Add your Supabase configuration:

```env
DATABASE_URL=your_supabase_database_connection_string
SUPABASE_URL=your_supabase_project_url
SUPABASE_KEY=your_supabase_anon_or_publishable_key
```

Do not upload your actual `.env` file to GitHub.

### 5. Configure the Supabase database

Create the required tables in your Supabase PostgreSQL database:

- users
- bugs
- comments
- history

The users table stores application profiles and links them to Supabase Auth using `auth_uid`.

The application uses the following roles:

- REPORTER
- DEVELOPER
- ADMIN

### 6. Run the application

From the project root, execute:

```bash
uvicorn app.main:app --reload
```

The FastAPI backend will be available at:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

Open the frontend through the configured application server.

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Register a new user |
| POST | `/auth/login` | Authenticate a user |
| GET | `/users` | Retrieve users |
| GET | `/bugs` | Retrieve bugs |
| POST | `/bugs` | Create a bug |
| GET | `/bugs/{bug_id}` | Retrieve bug details |
| PATCH | `/bugs/{bug_id}` | Update a bug |
| DELETE | `/bugs/{bug_id}` | Delete a bug (ADMIN only) |
| POST | `/bugs/{bug_id}/comments` | Add a comment |
| GET | `/stats` | Retrieve dashboard statistics |

Protected endpoints require a valid Supabase access token in the Authorization header.

## Authentication

Users can register and log in through the application.

Supabase Auth handles authentication, while the backend validates access tokens and associates authenticated users with their application profiles.

The backend determines the user's permissions based on their assigned role.

## Testing

Run the automated tests using:

```bash
pytest
```

Run tests against a separate test database where appropriate.

## Deployment

The application can be deployed using Render.

Basic deployment steps:

1. Push the project to GitHub.
2. Create a new Web Service on Render.
3. Connect your GitHub repository.
4. Configure the build command:

```bash
pip install -r requirements.txt
```

5. Configure the start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

6. Add the following environment variables in Render:

- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_KEY`

7. Deploy the application.
8. Test login, bug creation, status updates, comments, and deletion.

Make sure the frontend is served correctly and the backend CORS configuration allows the frontend origin if they are hosted separately.

## Security

- Authentication is handled through Supabase Auth.
- Protected API endpoints require authentication.
- Role-based permissions are enforced on the backend.
- Database credentials are stored in environment variables.
- The `.env` file must not be committed to GitHub.
- Administrative permissions should only be assigned to trusted users.

## Future Improvements

- Email notifications for bug updates
- File and screenshot attachments
- Advanced reporting and analytics
- Improved team collaboration
- Bug assignment notifications

## License

This project is intended for educational and demonstration purposes. Add an appropriate license before distributing it publicly.

## Live Link
https://bug-tracker-lite.onrender.com