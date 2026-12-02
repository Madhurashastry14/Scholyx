import { getProfileCompletion } from "../utils/profileCompletion.js";

function ProfileCompletion({ profile, fields, className = "" }) {
  const { completedCount, totalCount, percentage, missingFields } =
    getProfileCompletion(profile, fields);

  return (
    <section
      className={`profile-completion ${className}`.trim()}
      aria-label="Profile completion"
    >
      <div className="profile-completion-header">
        <div>
          <h2>Profile completion</h2>
          <p>
            {completedCount} of {totalCount} details provided
          </p>
        </div>
        <strong>{percentage}%</strong>
      </div>

      <div
        className="profile-progress-track"
        role="progressbar"
        aria-valuenow={percentage}
        aria-valuemin="0"
        aria-valuemax="100"
        aria-label="Profile completion percentage"
      >
        <div
          className="profile-progress-fill"
          style={{ width: `${percentage}%` }}
        />
      </div>

      {missingFields.length > 0 ? (
        <p className="profile-completion-note">
          Still to add: {missingFields.slice(0, 3).join(", ")}
          {missingFields.length > 3
            ? `, and ${missingFields.length - 3} more`
            : ""}
          . Optional information can remain blank.
        </p>
      ) : (
        <p className="profile-completion-note">
          Your profile is complete. Keep your details up to date for accurate
          scholarship eligibility checks.
        </p>
      )}
    </section>
  );
}

export default ProfileCompletion;
