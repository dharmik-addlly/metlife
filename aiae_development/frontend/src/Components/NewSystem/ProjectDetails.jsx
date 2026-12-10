import PersonPicker from "../../util/PersonPicker";

export default function ProjectDetails({ name, onNameChange, description, onDescriptionChange, owner, onOwnerChange, people, membersLoading }) {
  return (
    <div className="@container/project-details">
      <div className="grid grid-cols-1 gap-4 @min-[500px]/project-details:grid-cols-2">
        <div>
          <label htmlFor="project-name" className="label">
            Project name
          </label>
          <input
            id="project-name"
            maxLength={160}
            required
            className="field mt-1.5"
            value={name}
            onChange={(e) => onNameChange(e.target.value)}
            autoFocus
          />
        </div>

        <div>
          <span className="label">Project owner</span>
          <div className="mt-1.5">
            <PersonPicker
              personId={owner}
              onChange={onOwnerChange}
              people={people}
              placeholder={membersLoading ? "Loading workspace members…" : "Choose a project owner"}
              labelledBy="Project owner"
            />
          </div>
          {!membersLoading && people.length === 0 && <p className="hint mt-2">
            No active workspace members are available to own this project.
          </p>}
        </div>
      </div>

      <div className="mt-5">
        <label htmlFor="project-description" className="label">
          Description <span className="font-normal text-ink-3">(optional)</span>
        </label>
        <textarea
          id="project-description"
          maxLength={4000}
          className="field mt-1.5 min-h-[104px]"
          rows={2}
          value={description}
          onChange={(e) => onDescriptionChange(e.target.value)}
          placeholder="What should this project help your team do?"
        />
      </div>

    </div>
  );
}
