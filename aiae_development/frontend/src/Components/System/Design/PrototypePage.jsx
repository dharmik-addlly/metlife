import { Link, useParams } from "react-router-dom";
import PrototypeAndVersions from "./PrototypeAndVersions";

/** Open a backend system directly while the wider workspace still uses demo projects. */
export default function PrototypePage() {
  const { systemId } = useParams();
  return (
    <div className="flex flex-col gap-4 p-5">
      <div className="mx-auto w-full max-w-[1500px] text-sm text-ink-2">
        <Link to="/systems" className="underline">Systems</Link>
        <Link to={`/systems/${systemId}/planning`} className="ml-3 underline">Implementation planning</Link>
        <span className="ml-3">Project {systemId}</span>
      </div>
      <PrototypeAndVersions system={{ id: systemId }} />
    </div>
  );
}
