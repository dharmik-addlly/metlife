import { useMemo } from "react";
import { directoryUsers } from "../data/mockData";
import Dropdown from "./Dropdown";

export default function PersonPicker({
  personId,
  onChange,
  placeholder = "Choose a person",
  labelledBy,
  width = 320,
  disabled = false,
  showRole = false,
  people = directoryUsers,
}) {
  const options = useMemo(
    () =>
      people.map((u) => ({
        id: u.id,
        label: [u.name, u.title || u.role].filter(Boolean).join(" · "),
        detail: u.email,
        searchText: [u.name, u.email, u.title, u.role].filter(Boolean).join(" "),
        onSelect: () => onChange(u.id),
      })),
    [onChange, people],
  );

  const chosen = people.find((u) => u.id === personId);

  return (
    <Dropdown
      label={chosen ? [chosen.name, showRole && (chosen.title || chosen.role)].filter(Boolean).join(" · ") : placeholder}
      ariaLabel={labelledBy}
      icon={() => (
        <span className={`avatar avatar--20 ${chosen ? "" : "opacity-40"}`}>
          {chosen ? chosen.initials : "?"}
        </span>
      )}
      field
      full
      disabled={disabled}
      width={width}
      selected={personId ?? ""}
      searchable
      searchPlaceholder="Search name, email or role"
      emptySearchText="No matching people. Try another name, email or role."
      items={options}
    />
  );
}
