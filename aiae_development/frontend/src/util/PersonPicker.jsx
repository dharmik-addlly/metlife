import { useMemo } from "react";
import { directoryUsers } from "../data/mockData";
import Dropdown from "./Dropdown";

export default function PersonPicker({
  personId,
  onChange,
  placeholder = "Choose a person",
  labelledBy,
  width = 320,
}) {
  const options = useMemo(
    () =>
      directoryUsers.map((u) => ({
        id: u.id,
        label: `${u.name} · ${u.title}`,
        onSelect: () => onChange(u.id),
      })),
    [onChange],
  );

  const chosen = directoryUsers.find((u) => u.id === personId);

  return (
    <Dropdown
      label={chosen ? chosen.name : placeholder}
      ariaLabel={labelledBy}
      icon={() => (
        <span className={`avatar avatar--20 ${chosen ? "" : "opacity-40"}`}>
          {chosen ? chosen.initials : "?"}
        </span>
      )}
      field
      full
      width={width}
      items={options}
    />
  );
}
