import PersonPicker from "../../util/PersonPicker";

export default function ProjectDetails({ name, onNameChange, description, onDescriptionChange, owner, onOwnerChange, people, footer }) {
  return (
    <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-5">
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
              placeholder="Choose a project owner"
              labelledBy="Project owner"
            />
          </div>
        </div>
      </div>

      <div className="mt-5">
        <label htmlFor="project-description" className="label">
          Description <span className="font-normal text-ink-3">(optional)</span>
        </label>
        <textarea
          id="project-description"
          maxLength={4000}
          className="field mt-1.5 min-h-[72px]"
          rows={2}
          value={description}
          onChange={(e) => onDescriptionChange(e.target.value)}
          placeholder="Purpose of this project"
        />
      </div>

      {footer && <>
        <div className="rule my-5" />
        {footer}
      </>}
    </>
  );
}
