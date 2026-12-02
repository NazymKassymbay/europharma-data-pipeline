#!/usr/bin/env bash
# Starts Airflow 3 locally (scheduler + API server/UI + DAG processor) for this project.
# Usage:  ./start_airflow.sh      then open http://localhost:8080
set -e
cd "$(dirname "$0")"
PROJECT_DIR="$(pwd)"

export AIRFLOW_HOME="$PROJECT_DIR/airflow_home"          # Airflow config, metadata DB, logs
export AIRFLOW__CORE__DAGS_FOLDER="$PROJECT_DIR"         # airflow_dag.py lives in the project root
export AIRFLOW__CORE__LOAD_EXAMPLES=False                # hide Airflow's example DAGs
export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS="admin:admin"
export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_ALL_ADMINS=True  # local demo: no login screen
export OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES           # needed on macOS
export NO_PROXY="*"                                       # needed on macOS

source .venv/bin/activate
airflow standalone
