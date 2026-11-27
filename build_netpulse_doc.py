from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

project = Path.cwd()
shots = project / "screenshots"
out = project / "NetPulse_Project_Documentation.docx"

doc = Document()
section = doc.sections[0]
section.top_margin = Inches(0.65)
section.bottom_margin = Inches(0.65)
section.left_margin = Inches(0.75)
section.right_margin = Inches(0.75)

doc.styles["Normal"].font.name = "Calibri"
doc.styles["Normal"].font.size = Pt(10)

p = doc.add_paragraph()
p.style = "Title"
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.add_run("NetPulse Project Documentation")

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Complete Step-by-Step Reference - Hands-on Steps 1-8 and MySQL/Alembic Steps 9-13")
r.bold = True
r.font.size = Pt(13)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.add_run("Created: November 27, 2026\nProject: " + str(project)).italic = True

doc.add_heading("Purpose and Scope", level=1)
doc.add_paragraph(
    "This document records the complete NetPulse implementation in chronological order. "
    "It combines both source documents, identifies shared tasks, records commands and files, "
    "and includes screenshots or terminal-evidence images for future reference."
)

doc.add_heading("Final Status Summary", level=1)
summary = doc.add_table(rows=1, cols=3)
summary.alignment = WD_TABLE_ALIGNMENT.CENTER
for i, text in enumerate(["Area", "Status", "Evidence"]):
    summary.rows[0].cells[i].text = text
    summary.rows[0].cells[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
for row in [
    ("Steps 1-8 baseline", "COMPLETED", "9 pytest tests passed"),
    ("Live HTTP API", "COMPLETED", "201 registration, 200 patches, one alert, 409 duplicate"),
    ("Swagger/OpenAPI", "COMPLETED", "5 paths and 6 operations"),
    ("Steps 9-13 source", "COMPLETED", "MySQL, SQLAlchemy, Alembic and tests present"),
    ("Live MySQL execution", "NOT AVAILABLE", "No MySQL server/client in this environment"),
]:
    cells = summary.add_row().cells
    for i, text in enumerate(row):
        cells[i].text = text

doc.add_heading("Quick Execution Commands", level=1)
commands = [
    ("Enter project", 'cd "/home/shkoppul615/Desktop/Capstone/phase 4"'),
    ("Activate environment", "source .venv/bin/activate"),
    ("Run in-memory API", "uvicorn app.main:app --reload"),
    ("Open Swagger", "http://127.0.0.1:8000/docs"),
    ("Run tests", "python -m pytest -q"),
    ("Run MySQL mode", "NETPULSE_REPOSITORY=mysql uvicorn app.main:app --reload"),
    ("Apply migrations", "alembic upgrade head"),
    ("Check migration", "alembic current"),
    ("Stop server", "Press Ctrl+C in the server terminal"),
]
for label, command in commands:
    p = doc.add_paragraph(style="List Bullet")
    p.add_run(label + ": ").bold = True
    p.add_run(command)


def add_image(name, caption, width=6.7):
    path = shots / name
    if not path.exists():
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(path), width=Inches(width))
    c = doc.add_paragraph(caption)
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.runs[0].italic = True
    c.runs[0].font.size = Pt(9)


def add_step(number, title, task, files, verification, status="COMPLETED", screenshot=None):
    doc.add_page_break()
    doc.add_heading("Step " + str(number) + ": " + title, level=1)
    p = doc.add_paragraph()
    p.add_run("Status: ").bold = True
    p.add_run(status)
    doc.add_heading("Task performed", level=2)
    for text in task:
        doc.add_paragraph(text, style="List Bullet")
    doc.add_heading("Project files", level=2)
    for text in files:
        doc.add_paragraph(text, style="List Bullet")
    doc.add_heading("Commands / verification", level=2)
    for text in verification:
        doc.add_paragraph(text, style="List Number")
    if screenshot:
        doc.add_heading("Screenshot / evidence", level=2)
        add_image(screenshot[0], screenshot[1])

add_step(1, "Create project structure",
    ["Created the modular FastAPI package.", "Created routes, services, repositories, models and events folders.", "Added requirements.txt and README.md.", "Used in-memory storage in Steps 1-8."],
    ["app/main.py", "app/models.py", "app/events.py", "app/routes/devices.py", "app/services/device_service.py", "app/repositories/device_repository.py", "requirements.txt", "README.md"],
    ["python3 -m venv .venv", "source .venv/bin/activate", "python -m pip install -r requirements.txt"],
    screenshot=("swagger_overview.png", "Swagger UI showing the completed NetPulse application"))

add_step(2, "Define validated device models",
    ["Defined DeviceCreate, DeviceResponse, StatusUpdate and AlertResponse.", "Added router/switch/server types.", "Added online/offline status with online as default.", "Validated ip_address as IPv4."],
    ["app/models.py"],
    ["Inspect the Pydantic schema cards in /docs", "Send an IPv6 address and verify HTTP 422"],
    screenshot=("openapi_json.png", "Generated OpenAPI JSON from Pydantic models and routes"))

add_step(3, "Create in-memory repository",
    ["Created instance-level dictionary and alert list storage.", "Implemented add, list, get, status update and alert methods.", "Returned deep copies to prevent caller mutation.", "Kept storage details inside the repository."],
    ["app/repositories/device_repository.py"],
    ["Run service tests", "Restart Uvicorn and verify that memory data resets"],
    screenshot=("step8_pytest.png", "Repository behavior covered by pytest"))

add_step(4, "Implement service rules and alert hook",
    ["Created DeviceService accepting a repository.", "Added DeviceAlreadyExistsError and DeviceNotFoundError.", "Created an offline alert event hook.", "Avoided FastAPI and HTTP concerns inside the service."],
    ["app/services/device_service.py", "app/events.py"],
    ["Run pytest", "Inspect online-to-offline and repeated-offline tests"],
    screenshot=("step8_pytest.png", "Service transition tests in the passing suite"))

add_step(5, "Expose REST endpoints",
    ["Exposed POST /devices, GET /devices, GET /devices/{device_id}, PATCH /devices/{device_id}/status, GET /alerts and GET /health.", "Mapped duplicate IDs to 409 and missing IDs to 404.", "Connected routes to one shared repository/service instance."],
    ["app/routes/devices.py", "app/main.py"],
    ["uvicorn app.main:app --reload", "Open http://127.0.0.1:8000/docs"],
    screenshot=("swagger_overview.png", "All Swagger endpoints and schemas"))

add_step(6, "Implement and verify offline alerts",
    ["Completed create_offline_alert.", "Created a UTC timestamp and clear transition message.", "Saved alerts only through repository.save_alert().", "Repeated offline updates create no second alert."],
    ["app/events.py", "app/services/device_service.py", "app/repositories/device_repository.py"],
    ["Register RTR-101", "PATCH it offline twice", "GET /alerts and verify exactly one alert"],
    screenshot=("offline_alert_result.png", "Exactly one offline-transition alert"))

add_step(7, "Review API contract",
    ["Added Swagger examples to DeviceCreate and StatusUpdate.", "Documented 404 and 409 responses.", "Preserved success status codes.", "Explained that OpenAPI is generated from models and routes."],
    ["app/models.py", "app/routes/devices.py", "app/main.py"],
    ["Open /docs", "Open /openapi.json", "Confirm five paths and six operations"],
    screenshot=("openapi_json.png", "Generated OpenAPI contract"))

add_step(8, "Add automated tests and architecture evidence",
    ["Created isolated pytest fixtures.", "Tested registration, duplicate IDs, missing devices and alert transitions.", "Tested invalid IPv4 input.", "Tested repository replaceability."],
    ["tests/test_device_service.py", "README.md"],
    ["python -m pytest -q", "Final expected and achieved result: 9 passed"],
    screenshot=("step8_pytest.png", "Final pytest screenshot: 9 passed"))

add_step(9, "Add dependencies and database configuration",
    ["Added SQLAlchemy, PyMySQL, Alembic and python-dotenv.", "Created app/config.py.", "Created SQLAlchemy engine and get_db generator dependency."],
    ["requirements.txt", ".env.example", "app/config.py", "app/db/session.py", "app/db/__init__.py"],
    ["python -m pip install -r requirements.txt", "Verify package imports"],
    screenshot=("step13_mysql_contract.png", "Persistence dependencies and repository contract evidence"))

add_step(10, "Create SQLAlchemy ORM models",
    ["Kept Pydantic API schemas separate from ORM entities.", "Created devices and alerts models.", "Added timestamps and alert foreign-key/index information."],
    ["app/db/models.py"],
    ["Inspect ORM fields", "Run isolated SQLAlchemy repository test"],
    screenshot=("step13_mysql_contract.png", "ORM repository contract test evidence"))

add_step(11, "Configure Alembic and initial migration",
    ["Initialized Alembic.", "Set target_metadata to Base.metadata.", "Read DATABASE_URL from app/config.py.", "Created initial devices/alerts migration."],
    ["alembic.ini", "alembic/env.py", "alembic/versions/20261127_001_create_devices_and_alerts.py"],
    ["alembic revision --autogenerate -m \"create devices and alerts tables\"", "alembic upgrade head", "alembic current"],
    screenshot=("step11_alembic.png", "Alembic head and migration history"))

add_step(12, "Implement MySQL repository and dependency injection",
    ["Created MySqlDeviceRepository implementing the repository protocol.", "Added commit/rollback behavior.", "Translated integrity errors to DeviceAlreadyExistsError.", "Did not leak ORM objects into domain or route layers.", "Selected MySQL with NETPULSE_REPOSITORY=mysql."],
    ["app/repositories/mysql_device_repository.py", "app/routes/devices.py", "app/main.py", "app/db/session.py"],
    ["NETPULSE_REPOSITORY=mysql uvicorn app.main:app --reload", "Requires a running MySQL server and migration-applied database"],
    status="SOURCE COMPLETED - LIVE MYSQL REQUIRED",
    screenshot=("step13_mysql_contract.png", "SQLAlchemy repository contract evidence"))

add_step(13, "Add evolving migration and persistence tests",
    ["Added optional devices.location migration.", "Added SQLAlchemy isolated repository test fixture.", "Tested duplicate IDs and a single repeated-offline alert.", "Generated upgrade/downgrade SQL successfully."],
    ["alembic/versions/20261127_002_add_device_location.py", "tests/test_device_service.py", "README.md"],
    ["alembic upgrade head", "alembic downgrade -1", "alembic upgrade head", "python -m pytest -q"],
    status="COMPLETED - LIVE MYSQL APPLYMENT NOT AVAILABLE",
    screenshot=("step11_alembic.png", "Alembic migration head and history"))

# Live verification section
doc.add_page_break()
doc.add_heading("Live HTTP Verification Summary", level=1)
verify = doc.add_table(rows=1, cols=4)
verify.alignment = WD_TABLE_ALIGNMENT.CENTER
for i, text in enumerate(["Check", "Operation", "HTTP", "Result"]):
    verify.rows[0].cells[i].text = text
for row in [
    ("Health", "GET /health", "200", "status: ok"),
    ("Register", "POST /devices", "201", "RTR-101 created"),
    ("List", "GET /devices", "200", "Device returned"),
    ("Get", "GET /devices/RTR-101", "200", "Device returned"),
    ("Missing", "GET /devices/missing", "404", "Device not found"),
    ("Offline 1", "PATCH /devices/RTR-101/status", "200", "Status offline"),
    ("Offline 2", "PATCH /devices/RTR-101/status", "200", "Status offline"),
    ("Alert", "GET /alerts", "200", "Exactly one alert"),
    ("Duplicate", "POST /devices", "409", "Device already exists"),
    ("Invalid IPv4", "POST /devices", "422", "IPv4 validation error"),
]:
    cells = verify.add_row().cells
    for i, text in enumerate(row):
        cells[i].text = text

p = doc.add_paragraph()
p.add_run("Final test result: ").bold = True
p.add_run("9 tests passed, 1 external deprecation warning.")
p = doc.add_paragraph()
p.add_run("Live MySQL limitation: ").bold = True
p.add_run("A live MySQL server and credentials were unavailable, so live restart-persistence could not be executed here. Source implementation and migration SQL are complete.")
add_image("health_response.png", "Live GET /health browser response", 5.8)
add_image("swagger_overview.png", "Live Swagger UI with all NetPulse endpoints", 6.7)

for sec in doc.sections:
    sec.header.paragraphs[0].text = "NetPulse - Complete Project Reference"
    sec.header.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sec.footer.paragraphs[0].text = "NetPulse Capstone Documentation"
    sec.footer.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

doc.core_properties.title = "NetPulse Project Documentation"
doc.core_properties.subject = "Steps 1-13 implementation and verification"
doc.core_properties.author = "GitHub Copilot"
doc.save(out)
print(out)
