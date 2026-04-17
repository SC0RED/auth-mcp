.PHONY: install lint test check check-all format security naming sonar

# Colors for output
BLUE := \033[0;34m
YELLOW := \033[0;33m
RED := \033[0;31m
GREEN := \033[0;32m
NC := \033[0m # No Color

install:
	uv sync --all-extras

lint:
	uv run ruff check src/
	uv run ruff format --check src/
	uv run pyright src/
	uv run vulture src/

test:
	uv run pytest --cov=src --cov-fail-under=20 --cov-report=term-missing --cov-report=xml tests/

security:
	uv run bandit -r src/
	# Safety vulnerability scanning - using pip-audit instead of deprecated safety check
	uv run pip-audit

naming:
	@echo "Checking naming conventions..."
	python scripts/check_naming_conventions.py src/**/*.py
	python scripts/check_abbreviations.py src/**/*.py
	python scripts/check_imports.py
	scripts/check_branch_name.sh

sonar: ## Run SonarCloud analysis (pulls token from 1Password)
	@echo "$(BLUE)Running SonarCloud analysis...$(NC)"
	@echo "$(YELLOW)Fetching token from 1Password...$(NC)"
	@if ! command -v op &> /dev/null; then \
		echo "$(RED)Error: 1Password CLI not found$(NC)"; \
		echo "$(YELLOW)Install with: brew install --cask 1password-cli$(NC)"; \
		exit 1; \
	fi
	@if ! op account get &> /dev/null; then \
		echo "$(YELLOW)Signing in to 1Password...$(NC)"; \
		eval $$(op signin); \
	fi
	@SONAR_TOKEN=$$(op read "op://Engineering/SONAR_TOKEN/credential" 2>/dev/null) || { \
		echo "$(RED)Error: Could not read SONAR_TOKEN from 1Password$(NC)"; \
		echo "$(YELLOW)Make sure you have access to the Engineering vault$(NC)"; \
		exit 1; \
	}; \
	if command -v sonar-scanner >/dev/null 2>&1; then \
		echo "$(GREEN)Running analysis...$(NC)"; \
		SONAR_TOKEN=$$SONAR_TOKEN sonar-scanner; \
	else \
		echo "$(RED)sonar-scanner not installed$(NC)"; \
		echo "$(YELLOW)Install with: brew install sonar-scanner$(NC)"; \
		exit 1; \
	fi

check: lint test security naming
	@echo "✅ All local checks passed"

check-all: check
	@$(MAKE) sonar || true
	@echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
	@echo "✅ Completed all checks (SonarCloud optional for local dev)"
	@echo "Note: CI/CD will always run SonarCloud"

format:
	uv run ruff check --fix src/
	uv run ruff format src/

help: ## Show this help message
	@echo "Available targets:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(BLUE)%-15s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(YELLOW)Note: All secrets are pulled from 1Password on-demand$(NC)"
	@echo "$(YELLOW)No .env files needed!$(NC)"
