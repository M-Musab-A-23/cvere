import { useId, useRef, useState, type DragEvent } from "react";
import { cn } from "../../utils/cn";
import { Icon } from "./Icon";

export const CV_MAX_BYTES = 5 * 1024 * 1024;
const DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

/** Why a file cannot be used, or null when it can. Exported so forms can reuse the same rule. */
export function cvProblem(file: File, maxBytes = CV_MAX_BYTES): string | null {
  const name = file.name.toLowerCase();
  const isPdf = file.type === "application/pdf" || name.endsWith(".pdf");
  const isDocx = file.type === DOCX_TYPE || name.endsWith(".docx");
  const isImage = ["image/png", "image/jpeg"].includes(file.type) || /\.(png|jpe?g)$/.test(name);
  if (!isPdf && !isDocx && !isImage) return "Only PDF, Word (.docx) and image (PNG, JPEG) files are accepted.";
  if (file.size > maxBytes) return `The file is larger than ${Math.round(maxBytes / (1024 * 1024))} MB.`;
  if (file.size === 0) return "The file is empty.";
  return null;
}

type Props = {
  file: File | null;
  onChange: (file: File | null) => void;
  /** Upload progress from 0 to 100. When set, a progress bar is shown. */
  progress?: number;
  /** An error from the caller, for example from the server. A file problem is shown by the component itself. */
  error?: string;
  disabled?: boolean;
  maxBytes?: number;
  className?: string;
};

function size(bytes: number) {
  return bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/** The dashed CV drop zone: click, press Enter or drop a PDF or Word file. */
export function CvUpload({ file, onChange, progress, error, disabled, maxBytes = CV_MAX_BYTES, className }: Props) {
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [own, setOwn] = useState<string | null>(null);
  const shown = own ?? error;

  const take = (picked: File | undefined) => {
    if (!picked) return;
    const problem = cvProblem(picked, maxBytes);
    setOwn(problem);
    if (!problem) onChange(picked);
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    if (!disabled) take(e.dataTransfer.files?.[0]);
  };

  const uploading = progress !== undefined && progress < 100;

  return (
    <div className={cn("flex flex-col gap-ds-xs", className)}>
      <label
        htmlFor={inputId}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={cn(
          "flex flex-col items-center gap-[10px] rounded-lg border-[1.5px] border-dashed border-accent px-ds-lg py-7 text-center",
          "transition-colors duration-fast ease-out",
          "has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-[var(--color-focus-ring)]",
          dragging ? "bg-tint-accent-bg" : "bg-overlay",
          shown && "border-status-danger",
          disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer"
        )}
      >
        <input
          ref={input}
          id={inputId}
          type="file"
          accept={`application/pdf,.pdf,${DOCX_TYPE},.docx,image/png,.png,image/jpeg,.jpg,.jpeg`}
          disabled={disabled}
          aria-describedby={`${inputId}-note`}
          aria-invalid={shown ? true : undefined}
          className="sr-only"
          onChange={(e) => {
            take(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <span className="flex rounded-full bg-tint-accent-bg p-[10px] text-accent">
          <Icon name={file ? "file-text" : "upload"} size={24} />
        </span>
        {file ? (
          <>
            <span className="max-w-full truncate text-label-m text-ink">{file.name}</span>
            <span className="text-label-s text-ink-muted">{size(file.size)}</span>
          </>
        ) : (
          <>
            <span className="text-label-m text-ink">Drop your CV here or browse</span>
            <span className="text-label-s text-ink-muted">PDF or Word (.docx), up to {Math.round(maxBytes / (1024 * 1024))} MB. Text-based files work best; a photo of a CV (PNG or JPEG) is read by text recognition where the site supports it.</span>
          </>
        )}
        {progress !== undefined && (
          <span
            role="progressbar"
            aria-label="Upload progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(progress)}
            className="mt-1 block h-1.5 w-full overflow-hidden rounded-full bg-overlay"
          >
            <span className="block h-full rounded-full bg-accent transition-[width] duration-base ease-out" style={{ width: `${progress}%` }} />
          </span>
        )}
      </label>
      <div id={`${inputId}-note`} className="flex items-center justify-between gap-ds-sm">
        <p role={shown ? "alert" : undefined} className={cn("text-label-s", shown ? "text-status-danger" : "text-ink-muted")}>
          {shown ?? (uploading ? "Uploading…" : file ? "Ready to submit." : "")}
        </p>
        {file && !uploading && !disabled && (
          <button
            type="button"
            onClick={() => {
              setOwn(null);
              onChange(null);
            }}
            className="focus-ring rounded-sm text-label-s text-accent hover:text-accent-hover"
          >
            Remove
          </button>
        )}
      </div>
    </div>
  );
}
