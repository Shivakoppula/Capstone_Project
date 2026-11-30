import os


# Tests use isolated configuration, not a developer's local database credentials.
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
