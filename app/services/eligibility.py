"""Server-side eligibility engine.

Every check is performed against database values. The frontend never decides
whether a student is eligible; it only renders the result returned here.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from app.models import StudentProfile


@dataclass
class CriterionResult:
    key: str
    label: str
    required: str
    actual: str
    passed: bool
    missing: bool = False


@dataclass
class EligibilityResult:
    eligible: bool
    checks: list[CriterionResult] = field(default_factory=list)
    missing_profile_fields: list[str] = field(default_factory=list)

    @property
    def failed_checks(self) -> list[CriterionResult]:
        return [check for check in self.checks if not check.passed]

    @property
    def passed_count(self) -> int:
        return sum(1 for check in self.checks if check.passed)

    @property
    def summary(self) -> str:
        if self.eligible:
            return "You satisfy all the eligibility requirements for this placement drive."
        if not self.checks:
            return "Eligibility requirements could not be evaluated for this drive."
        failed = len(self.failed_checks)
        return (
            f"You do not satisfy {failed} of {len(self.checks)} eligibility "
            f"criteria for this drive."
        )


def _num(value) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _fmt_num(value, suffix: str = "") -> str:
    if value is None:
        return "Not required"
    num = _num(value)
    # Avoid ugly trailing zeros: 7.50 -> 7.5, 8.00 -> 8
    if num == num.to_integral():
        rendered = f"{num:.0f}"
    else:
        rendered = f"{num:.2f}".rstrip("0").rstrip(".")
    return f"{rendered}{suffix}"


def evaluate_drive(drive, student: StudentProfile) -> EligibilityResult:
    """Compare a student's profile with a drive's eligibility criteria."""
    result = EligibilityResult(eligible=True)
    criteria = drive.eligibility
    missing: list[str] = []

    def add_check(
        key: str,
        label: str,
        required: str,
        actual_value,
        compare,
        actual_display: str | None = None,
        missing_label: str | None = None,
    ):
        if actual_value is None or actual_value == "":
            result.checks.append(
                CriterionResult(
                    key=key,
                    label=label,
                    required=required,
                    actual="Not provided",
                    passed=False,
                    missing=True,
                )
            )
            result.eligible = False
            if missing_label and missing_label not in missing:
                missing.append(missing_label)
            return
        display = actual_display if actual_display is not None else str(actual_value)
        passed = bool(compare(actual_value))
        result.checks.append(
            CriterionResult(
                key=key,
                label=label,
                required=required,
                actual=display,
                passed=passed,
            )
        )
        if not passed:
            result.eligible = False

    if criteria is None:
        return result

    # CGPA ---------------------------------------------------------------
    if criteria.min_cgpa is not None:
        add_check(
            "cgpa",
            "Minimum CGPA",
            _fmt_num(criteria.min_cgpa),
            _num(student.cgpa),
            lambda value: value >= _num(criteria.min_cgpa),
            actual_display=_fmt_num(student.cgpa),
            missing_label="CGPA",
        )

    # Branch -------------------------------------------------------------
    allowed_branches = drive.branch_names
    if allowed_branches:
        add_check(
            "branch",
            "Eligible branch",
            ", ".join(allowed_branches),
            (student.branch or "").upper() or None,
            lambda value: value in {b.upper() for b in allowed_branches},
            actual_display=student.branch or "Not provided",
            missing_label="Branch",
        )

    # Backlogs -----------------------------------------------------------
    if criteria.max_active_backlogs is not None:
        add_check(
            "active_backlogs",
            "Active backlogs",
            f"Maximum {criteria.max_active_backlogs}",
            student.active_backlogs,
            lambda value: int(value) <= int(criteria.max_active_backlogs),
            actual_display=str(student.active_backlogs),
            missing_label="Active backlogs",
        )

    if criteria.max_previous_backlogs is not None:
        add_check(
            "previous_backlogs",
            "Previous backlogs",
            f"Maximum {criteria.max_previous_backlogs}",
            student.previous_backlogs,
            lambda value: int(value) <= int(criteria.max_previous_backlogs),
            actual_display=str(student.previous_backlogs),
            missing_label="Previous backlogs",
        )

    # Percentages --------------------------------------------------------
    if criteria.min_tenth_percentage is not None:
        add_check(
            "tenth",
            "10th percentage",
            f"Minimum {_fmt_num(criteria.min_tenth_percentage, '%')}",
            _num(student.tenth_percentage),
            lambda value: value >= _num(criteria.min_tenth_percentage),
            actual_display=_fmt_num(student.tenth_percentage, "%"),
            missing_label="10th percentage",
        )

    if criteria.min_twelfth_percentage is not None:
        add_check(
            "twelfth",
            "12th / Diploma percentage",
            f"Minimum {_fmt_num(criteria.min_twelfth_percentage, '%')}",
            _num(student.twelfth_percentage),
            lambda value: value >= _num(criteria.min_twelfth_percentage),
            actual_display=_fmt_num(student.twelfth_percentage, "%"),
            missing_label="12th percentage",
        )

    # Graduation year ----------------------------------------------------
    if criteria.graduation_year is not None:
        add_check(
            "graduation_year",
            "Graduation year",
            str(criteria.graduation_year),
            student.graduation_year,
            lambda value: int(value) == int(criteria.graduation_year),
            actual_display=str(student.graduation_year),
            missing_label="Graduation year",
        )

    # Required skills ----------------------------------------------------
    required_skills = drive.required_skill_names
    if required_skills:
        student_skill_objects = student.skills
        missing_skills = student.has_skills(required_skills)
        result.checks.append(
            CriterionResult(
                key="skills",
                label="Required skills",
                required=", ".join(required_skills),
                actual=(
                    ", ".join(sorted(student.all_skill_names))
                    if student_skill_objects
                    else "No skills added"
                ),
                passed=not missing_skills,
                missing=not student_skill_objects,
            )
        )
        if missing_skills:
            result.eligible = False

    result.missing_profile_fields = missing
    return result


def profile_ready_for_application(student: StudentProfile) -> tuple[bool, list[str]]:
    """Core academic fields required before any application can be submitted."""
    required = {
        "branch": student.branch,
        "CGPA": student.cgpa,
        "10th percentage": student.tenth_percentage,
        "12th percentage": student.twelfth_percentage,
        "graduation year": student.graduation_year,
    }
    missing = [label for label, value in required.items() if value is None or value == ""]
    return (not missing, missing)
