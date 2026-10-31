import os

# Use a throwaway database for tests, and point the model client at a port with nothing on it.
os.environ["DATABASE_URL"] = "sqlite:///./test_cvere.db"
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:1"
