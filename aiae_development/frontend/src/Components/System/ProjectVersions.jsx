import NumberedTable from "../../util/NumberedTable";
import { useMemo, useState } from "react";
import {
  ArrowPathIcon,
  CheckCircleIcon,
  PlusIcon,
} from "@heroicons/react/24/outline";
import {
  useActivateSystemVersionMutation,
  useCreateSystemVersionMutation,
  useGetSystemVersionsQuery,
} from "../../features/systems/systemsApi";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";
import { useToast } from "../ToastNotifications";

const ICON = { strokeWidth: 1.75 };

const STATUS_LABELS = {
  draft: "Draft",
  review: "In review",
  approved: "Approved",
  released: "Released",
  superseded: "Superseded",
};

const formatDate = (value) =>
  value
    ? new Date(value).toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "—";

export default function ProjectVersions({ system }) {
  const { data, isLoading, isError, refetch } = useGetSystemVersionsQuery(
    system.id,
  );
  const [createVersion, createState] = useCreateSystemVersionMutation();
  const [activateVersion, activateState] = useActivateSystemVersionMutation();
  const { notify } = useToast();
  const [error, setError] = useState("");

  const versions = useMemo(
    () => [...(unwrapApi(data) ?? [])].sort((a, b) => b.version_no - a.version_no),
    [data],
  );

  const create = async () => {
    setError("");
    try {
      const created = await createVersion({
        systemId: system.id,
        basedOnId: system.workingVersionId,
      }).unwrap();
      const version = unwrapApi(created);
      notify({
        level: "success",
        category: "System",
        title: "Version created",
        detail: `Version ${version.version_no} is ready to work on.`,
      });
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Could not create a version."));
    }
  };

  const activate = async (version) => {
    setError("");
    try {
      await activateVersion({
        systemId: system.id,
        versionId: version.id,
      }).unwrap();
      notify({
        level: "success",
        category: "System",
        title: "Working version changed",
        detail: `Version ${version.version_no} is now the working version.`,
      });
    } catch (requestError) {
      setError(
        getErrorMessage(requestError, "Could not activate this version."),
      );
    }
  };

  return (
    <div className="px-5 py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] leading-5 text-ink-2">
          Working version:{" "}
          <span className="font-semibold text-ink">
            {system.workingVersionNo ? `Version ${system.workingVersionNo}` : "—"}
          </span>
        </p>

        <span className="flex items-center gap-2">
          <button
            type="button"
            className="icon-btn"
            aria-label="Refresh versions"
            onClick={() => refetch()}
          >
            <ArrowPathIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            disabled={createState.isLoading}
            onClick={create}
          >
            <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            {createState.isLoading ? "Creating…" : "New version"}
          </button>
        </span>
      </div>

      {error && (
        <p
          role="alert"
          className="mt-3 rounded-ctl border border-danger-200 bg-danger-50 px-3 py-2 text-[13px] leading-5 text-danger-700"
        >
          {error}
        </p>
      )}

      {isLoading ? (
        <div className="mt-4 h-24 animate-pulse rounded-ctl bg-n-50" />
      ) : isError ? (
        <p className="mt-4 text-[13px] leading-5 text-ink-3">
          Versions could not be loaded.
        </p>
      ) : versions.length === 0 ? (
        <p className="mt-4 text-[13px] leading-5 text-ink-3">
          No versions yet.
        </p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <NumberedTable className="w-full min-w-[560px] border-collapse text-left">
            <thead>
              <tr className="border-b border-line bg-n-25">
                {["Version", "Status", "Created", ""].map((heading) => (
                  <th
                    key={heading}
                    scope="col"
                    className="eyebrow px-3 py-2.5 whitespace-nowrap"
                  >
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {versions.map((version) => {
                const working = version.id === system.workingVersionId;
                return (
                  <tr
                    key={version.id}
                    className="border-b border-line last:border-0"
                  >
                    <td className="px-3 py-3 text-[13px] leading-5 font-semibold text-ink">
                      Version {version.version_no}
                      {working && (
                        <span className="ml-2 inline-flex items-center gap-1 text-xs font-semibold text-success-700">
                          <CheckCircleIcon
                            className="h-3.5 w-3.5"
                            aria-hidden="true"
                            {...ICON}
                          />
                          Working
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-[13px] leading-5 text-ink-2">
                      {STATUS_LABELS[version.status] ?? version.status}
                    </td>
                    <td className="px-3 py-3 text-[13px] leading-5 whitespace-nowrap text-ink-3">
                      {formatDate(version.created_at)}
                    </td>
                    <td className="px-3 py-3 text-right">
                      {!working && (
                        <button
                          type="button"
                          className="link-btn text-[13px]"
                          disabled={activateState.isLoading}
                          onClick={() => activate(version)}
                        >
                          Make working
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </NumberedTable>
        </div>
      )}
    </div>
  );
}
