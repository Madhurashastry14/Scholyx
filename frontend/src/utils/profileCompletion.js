const PROFILE_FIELDS = [
  { name: "full_name", label: "Full name" },
  { name: "date_of_birth", label: "Date of birth" },
  { name: "gender", label: "Gender" },
  { name: "state", label: "State or union territory" },
  { name: "district", label: "District" },
  { name: "category", label: "Category" },
  { name: "college", label: "College" },
  { name: "course", label: "Course" },
  { name: "branch", label: "Branch" },
  { name: "year_of_study", label: "Year of study" },
  { name: "percentage", label: "Percentage" },
  { name: "cgpa", label: "CGPA" },
  { name: "family_income", label: "Annual family income" },
  { name: "pwd", label: "Person with disability" },
  { name: "minority", label: "Minority status" },
];

function isProvided(value) {
  return value !== "" && value !== null && value !== undefined;
}

export function getAcademicScoreType(profile = {}) {
  return isProvided(profile.cgpa) && !isProvided(profile.percentage)
    ? "cgpa"
    : "percentage";
}

export function getProfileFields(academicScoreType = "percentage") {
  const unusedScoreType =
    academicScoreType === "cgpa" ? "percentage" : "cgpa";
  return PROFILE_FIELDS.filter(({ name }) => name !== unusedScoreType);
}

export function getProfileCompletion(profile = {}, fields) {
  const completionFields =
    fields || getProfileFields(getAcademicScoreType(profile));
  const missingFields = completionFields
    .filter(({ name }) => {
      const value = profile?.[name];
      return value === "" || value === null;
    })
    .map(({ label }) => label);
  const completedCount = completionFields.length - missingFields.length;

  return {
    completedCount,
    totalCount: completionFields.length,
    percentage: Math.round(
      (completedCount / completionFields.length) * 100,
    ),
    missingFields,
  };
}
