import json
import os
import subprocess
import sys

import pytest


def test_persistent_command_line_workflow(tmp_path):
    env = {**os.environ, "SAGA_DATABASE_URL": f"sqlite:///{tmp_path / 'saga.db'}"}

    def run(*arguments):
        result = subprocess.run([sys.executable, "-m", "Design_pattern.sagas", *arguments],
                                env=env, check=True, capture_output=True, text=True)
        return json.loads(result.stdout)

    onboarding = run("onboard", "node-1", "192.0.2.1")
    assert onboarding["status"] == "COMPLETED"
    assert run("status", onboarding["saga_id"])["status"] == "COMPLETED"
    assert run("offline", "node-1", "--fail-notification")["status"] == "ESCALATION_UNDELIVERED"


def test_mysql_command_line_workflow(session_factory):
    url = os.environ.get("SAGA_TEST_MYSQL_URL")
    if not url:
        pytest.skip("Set SAGA_TEST_MYSQL_URL to run the MySQL CLI test")
    env = {**os.environ, "SAGA_DATABASE_URL": url}

    def run(*arguments):
        result = subprocess.run([sys.executable, "-m", "Design_pattern.sagas", *arguments],
                                env=env, check=True, capture_output=True, text=True)
        return json.loads(result.stdout)

    onboarding = run("onboard", "mysql-node", "192.0.2.2")
    assert onboarding["status"] == "COMPLETED"
    assert run("status", onboarding["saga_id"])["status"] == "COMPLETED"
    assert run("offline", "mysql-node", "--fail-notification")["status"] == "ESCALATION_UNDELIVERED"