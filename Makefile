.DEFAULT_GOAL := help
.PHONY: help website-build website-serve website-clean erp-install erp-check erp-test

PORT ?= 8000

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

website-build: ## Build the website into website/dist
	cd website && python3 build.py

website-serve: website-build ## Build and serve the website at http://localhost:$(PORT)
	cd website/dist && python3 -m http.server $(PORT)

website-clean: ## Remove the built website
	rm -rf website/dist

erp-install: ## Install ERP dependencies
	cd erp && npm ci

erp-check: ## Run ERP static checks, typecheck and lint (same as CI)
	cd erp && npm run check:static && npm run typecheck --workspaces --if-present && npm run typecheck:scripts && npm run lint

erp-test: ## Run ERP unit tests
	cd erp && npm run test:unit
