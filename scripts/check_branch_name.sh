#!/bin/bash
#
# Branch Name Checker
#
# Validates git branch names follow App conventions:
# - Long-lived: development, testing, demo, production
# - Feature: feature/{ticket-id}-{description}
# - Bugfix: bugfix/{ticket-id}-{description}
# - Hotfix: hotfix/{ticket-id}-{description}
#
# Returns:
# - 0: Branch name is valid
# - 1: Branch name violates conventions
#

set -euo pipefail

# Get current branch name
BRANCH_NAME=$(git rev-parse --abbrev-ref HEAD)

# Function to print error and exit
error_exit() {
    echo "Branch name violation: $1"
    echo ""
    echo "Valid patterns:"
    echo "  - Long-lived: development, testing, demo, production"
    echo "  - Feature: feature/{ticket-id}-{description}"
    echo "  - Bugfix: bugfix/{ticket-id}-{description}"
    echo "  - Hotfix: hotfix/{ticket-id}-{description}"
    echo ""
    echo "Examples:"
    echo "  - feature/SF-123-add-user-auth"
    echo "  - bugfix/SF-456-fix-login-error"
    echo "  - hotfix/SF-789-critical-security-patch"
    exit 1
}

# Function to validate ticket ID format
validate_ticket_id() {
    local ticket_id="$1"

    # Check if ticket ID matches pattern: 2+ uppercase letters, dash, 1+ digits
    if [[ ! $ticket_id =~ ^[A-Z]{2,}-[0-9]+$ ]]; then
        error_exit "Ticket ID '$ticket_id' must be format: {PROJECT}-{NUMBER} (e.g., SF-123, PROJ-456)"
    fi
}

# Function to validate description format
validate_description() {
    local description="$1"

    # Check minimum length
    if [[ ${#description} -lt 3 ]]; then
        error_exit "Description '$description' must be at least 3 characters"
    fi

    # Check maximum length
    if [[ ${#description} -gt 50 ]]; then
        error_exit "Description '$description' must be 50 characters or less"
    fi

    # Check format: lowercase letters, numbers, hyphens only
    if [[ ! $description =~ ^[a-z0-9-]+$ ]]; then
        error_exit "Description '$description' must contain only lowercase letters, numbers, and hyphens"
    fi

    # Must not start or end with hyphen
    if [[ $description =~ ^- ]] || [[ $description =~ -$ ]]; then
        error_exit "Description '$description' cannot start or end with hyphen"
    fi

    # Must not have consecutive hyphens
    if [[ $description =~ -- ]]; then
        error_exit "Description '$description' cannot contain consecutive hyphens"
    fi
}

# Function to validate feature/bugfix/hotfix branch format
validate_branch_with_ticket() {
    local branch_type="$1"
    local branch_suffix="$2"

    # Split to get ticket-id and description
    # Format: {PROJECT}-{NUMBER}-{description}
    if [[ ! $branch_suffix =~ ^([A-Z]{2,}-[0-9]+)-(.+)$ ]]; then
        error_exit "$branch_type branch must follow format: $branch_type/{ticket-id}-{description}"
    fi

    local ticket_id="${BASH_REMATCH[1]}"
    local description="${BASH_REMATCH[2]}"

    validate_ticket_id "$ticket_id"
    validate_description "$description"
}

# Main validation logic
case "$BRANCH_NAME" in
    # Long-lived environment branches
    development|testing|demo|production)
        echo "Valid environment branch: $BRANCH_NAME"
        exit 0
        ;;

    # Feature branches
    feature/*)
        branch_suffix="${BRANCH_NAME#feature/}"
        validate_branch_with_ticket "feature" "$branch_suffix"
        echo "Valid feature branch: $BRANCH_NAME"
        exit 0
        ;;

    # Bugfix branches
    bugfix/*)
        branch_suffix="${BRANCH_NAME#bugfix/}"
        validate_branch_with_ticket "bugfix" "$branch_suffix"
        echo "Valid bugfix branch: $BRANCH_NAME"
        exit 0
        ;;

    # Hotfix branches
    hotfix/*)
        branch_suffix="${BRANCH_NAME#hotfix/}"
        validate_branch_with_ticket "hotfix" "$branch_suffix"
        echo "Valid hotfix branch: $BRANCH_NAME"
        exit 0
        ;;

    # Special Git branches (allow but warn)
    HEAD|main|master)
        echo "Warning: Using special Git branch '$BRANCH_NAME'"
        echo "   Consider using environment branches: development, testing, demo, production"
        exit 0
        ;;

    # Invalid branch name
    *)
        error_exit "Branch name '$BRANCH_NAME' does not follow naming conventions"
        ;;
esac
