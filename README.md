# Corporate Expense Tracker

**Live Demo:** [cet.swedencentral.cloudapp.azure.com](http://cet.swedencentral.cloudapp.azure.com)

## 1. System Overview
Corporate Expense Tracker is an end-to-end, containerized enterprise platform developed as a personal project to demonstrate full-stack software engineering, event-driven microservices, DevOps automation, and data engineering workflows. The system manages the complete lifecycle of corporate expenditures—from submission and multi-tier approval workflows to asynchronous PDF/email notifications, automated ETL data cleaning, statistical anomaly detection, and executive Excel reporting.

---

## 2. Core Technologies
- **Backend & Microservices:** Java (Spring Boot, Spring Security, JWT), Kotlin (`cet_worker` asynchronous service), RabbitMQ, RESTful APIs
- **Frontend:** React, Next.js, TypeScript, Tailwind CSS (Role-Based UI, Bilingual EN/SR support)
- **Databases:** PostgreSQL (`cet_backend_db` and `cet_worker_db`), SQLite (local ETL fallback)
- **Data Engineering & Analytics (`cet_etl`):** Python, Pandas, SQLAlchemy, OpenPyXL, JSON/CSV Codebooks
- **DevOps & Cloud Infrastructure:** Docker, Docker Compose, GitHub Actions (CI/CD), Nginx Reverse Proxy, Linux (Microsoft Azure VM)

---

## 3. System Architecture & Key Features

### Event-Driven Microservices & RBAC
- **Decoupled Services:** Independent backend (`cet_backend`), asynchronous worker (`cet_worker`), and frontend (`cet_frontend`) services orchestrated via Docker Compose.
- **Asynchronous Processing:** Expense status updates and reporting events are published to **RabbitMQ** and consumed by the Kotlin worker service to generate PDF documents (iTextPDF) and dispatch automated email notifications without blocking main API threads.
- **Role-Based Access Control (RBAC):** Supports **Admin**, **Manager**, and **Employee** roles secured with stateless JWT authentication. Includes a self-healing scheduled data replenisher and an interactive demo login widget for instant testing.

### Automated Python ETL, Reconciliation & Anomaly Detection (`cet_etl`)
- **Extract & Data Cleaning:** Ingests raw Excel expense submissions (`raw_expenses_input.xlsx`), normalizes text fields, validates numeric constraints and dates, and maps unstructured categories against an external JSON codebook (`codebooks.json`).
- **Audit Logging:** Isolates invalid records into `rejected_expenses.xlsx` with explicit failure reasons rather than silently dropping data, while loading valid records into PostgreSQL.
- **Statistical Anomaly Detection:** Flags high-value outliers (using category-level Z-score and threshold rules) as well as potential duplicate submissions.
- **Cross-System Source Reconciliation:** Reconciles approved database transactions against external accounting CSV ledgers (`source_accounting_ledger.csv`) to detect amount variances or unrecorded entries.
- **Executive Reporting:** Executes SQL aggregations (`JOIN`, `GROUP BY`) and exports a formatted, 5-sheet Excel workbook (`executive_expense_report.xlsx`) covering KPIs, category breakdowns, anomalies, reconciliation results, and full audit logs.

### DevOps & Cloud Deployment
- **Containerization & Reverse Proxy:** Multi-container architecture managed via Docker Compose and routed through an **Nginx** reverse proxy on a Linux-based **Microsoft Azure Virtual Machine**.
- **CI/CD Pipeline:** Automated build, testing, and deployment workflows configured with **GitHub Actions**.

---

## 4. Interface & Pipeline Documentation

### System Architecture & Overview
<img width="1155" height="1155" alt="cet" src="https://github.com/user-attachments/assets/99853784-5eb0-4890-99ea-3b4df3eb2c30" />

### Demo Access & Role-Based Login
<img width="1386" height="788" alt="login" src="https://github.com/user-attachments/assets/7280ee00-a268-4b6b-b986-6ebac1660d6e" />

### Admin Dashboard & Expense Approvals
<img width="1903" height="922" alt="dashboard" src="https://github.com/user-attachments/assets/2610e491-af8c-4c4b-817f-4e3e91f89f64" />

### Python ETL Anomaly Detection & Source Reconciliation (Excel)
<img width="569" height="326" alt="excel" src="https://github.com/user-attachments/assets/b12ec33f-2e99-4128-8ddc-de700c53ba71" />

### CI/CD Pipeline (GitHub Actions)
<img width="1748" height="911" alt="actions" src="https://github.com/user-attachments/assets/a877aeba-b098-477b-8772-e17474ea3f28" />

---

## 5. Local Setup & Execution

### Full-Stack Application (Docker Compose)
1. Clone the repository and navigate to the project root:
   ```bash
   git clone [https://github.com/Strajja/Corporate_Expense_Tracker.git](https://github.com/Strajja/Corporate_Expense_Tracker.git)
   cd Corporate_Expense_Tracker
   ```
2. Create a `.env` file in the root directory with your database and message broker credentials:
   ```env
   DB_PASS=your_db_password
   RABBIT_PASS=your_rabbitmq_password
   ```
3. Build and start all containers:
   ```bash
   docker compose up -d --build
   ```
4. Access the frontend at `http://localhost:3000` (or via Nginx on port `80`).

### Python ETL & Reporting Pipeline (`cet_etl`)
1. Navigate to the ETL module directory and activate a virtual environment:
   ```bash
   cd cet_etl
   python -m venv venv
   # Windows:
   .\venv\Scripts\Activate.ps1
   # Linux/macOS:
   source venv/bin/activate
   ```
2. Install required dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the ETL, anomaly detection, and Excel reporting pipeline:
   ```bash
   python expense_pipeline.py
   ```
   This generates `rejected_expenses.xlsx` (audit log for invalid inputs) and `executive_expense_report.xlsx` (5-sheet analytical report).
