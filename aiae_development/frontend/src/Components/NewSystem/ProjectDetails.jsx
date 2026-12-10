import { useState } from "react";
import { MIN_PROJECT_NAME_LENGTH, MAX_PROJECT_NAME_LENGTH, projectNameError } from "../../util/projectName";
import { textError } from "../../util/textValidation";
import PersonPicker from "../../util/PersonPicker";

export default function ProjectDetails({ name, onNameChange, description, onDescriptionChange, owner, onOwnerChange, people, membersLoading }) {
  const [nameTouched, setNameTouched] = useState(false);
  const nameError = nameTouched || name.length ? projectNameError(name) : "";
  const descriptionError = textError(description, "Description", { required: false });
  return (
    <div className="@container/project-details">
      <div className="grid grid-cols-1 gap-4 @min-[500px]/project-details:grid-cols-2">
        <div>
          <label htmlFor="project-name" className="label">
            Project name
          </label>
          <input
            id="project-name"
            minLength={MIN_PROJECT_NAME_LENGTH}
            maxLength={MAX_PROJECT_NAME_LENGTH}
            aria-invalid={Boolean(nameError)}
            aria-describedby={nameError ? "project-name-error" : undefined}
            onBlur={() => setNameTouched(true)}
            required
            className="field mt-1.5 aria-[invalid=true]:border-danger-700"
            value={name}
            onChange={(e) => onNameChange(e.target.value)}
            autoFocus
          />
          {nameError && <p id="project-name-error" role="status" className="mt-1 text-ui text-danger-700">{nameError}</p>}
        </div>

        <div>
          <span className="label">Project owner</span>
          <div className="mt-1.5">
            <PersonPicker
              personId={owner}
              onChange={onOwnerChange}
              people={people}
              disabled={membersLoading || people.length === 0}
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
          aria-invalid={Boolean(descriptionError)}
          maxLength={2000}
          className="field mt-1.5 min-h-[104px]"
          rows={2}
          value={description}
          onChange={(e) => onDescriptionChange(e.target.value)}
          placeholder="What should this project help your team do?"
        />
        {descriptionError && <p role="status" className="mt-1 text-ui text-danger-700">{descriptionError}</p>}
      </div>

    </div>
  );
}
