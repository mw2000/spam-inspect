import os
import json
from web3 import Web3
from typing import Dict, Any, List, TypedDict

class Config(TypedDict):
    non_prod_rpc: str
    rpc_urls: List[str]
    output_file: str
    backfill_db: str
    # PostgreSQL connection details
    pg_host: str
    pg_port: int
    pg_database: str
    pg_user: str
    pg_password: str
    pg_min_connections: int
    pg_max_connections: int

def get_w3(config: Config) -> Web3:
    return Web3(Web3.HTTPProvider(config['non_prod_rpc']))

def get_config() -> Config:
    return load_config()

def get_rpc_urls(config: Config) -> List[str]:
    return config['rpc_urls']

def load_config() -> Config:
    """Load configuration from config.json"""
    project_dir = os.path.dirname(os.path.dirname(__file__))  # Go up one level from utils
    config_path = os.path.join(project_dir, 'config.json')
    with open(config_path, 'r') as f:
        return json.load(f)