
import {
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from "react";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  LoaderCircle,
  Upload,
} from "lucide-react";
import { Link } from "react-router-dom";

import {
  datasetsApi,
  type DatasetUploadResponse,
} from "../services/datasets";

import "./DatasetsPage.css";

const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;

function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 Bytes";

  const units = ["Bytes", "KB", "MB", "GB"];
  const index = Math.floor(Math.log(bytes) / Math.log(1024));

  return `${(bytes / 1024 ** index).toFixed(index === 0 ? 0 : 2)} ${units[index]}`;
}

function formatDate(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return value;

  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export default function DatasetsPage() {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState("");
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadedDataset, setUploadedDataset] =
    useState<DatasetUploadResponse | null>(null);

  const handleFile = (file: File | undefined) => {
    if (!file) return;

    setUploadError(null);
    setUploadedDataset(null);
    setSelectedFile(null);

    const filename = file.name.toLowerCase();
    const supported =
      filename.endsWith(".csv") || filename.endsWith(".xlsx");

    if (!supported) {
      setUploadError("Unsupported file format. Please select a CSV or XLSX file.");
      return;
    }

    if (file.size > MAX_UPLOAD_BYTES) {
      setUploadError("The file exceeds the 50 MB upload limit.");
      return;
    }

    if (file.size === 0) {
      setUploadError("The selected file is empty.");
      return;
    }

    setSelectedFile(file);
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    handleFile(event.target.files?.[0]);

    // Allow selecting the same file again after an upload or validation error.
    event.target.value = "";
  };

  const handleDragOver = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setIsDragging(false);
    handleFile(event.dataTransfer.files[0]);
  };

  const handleUpload = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!selectedFile || uploading) return;

    setUploading(true);
    setUploadError(null);
    setUploadedDataset(null);

    try {
      const response = await datasetsApi.upload(
        selectedFile,
        datasetName.trim() || undefined,
      );

      setUploadedDataset(response);
    } catch (error) {
      setUploadError(
        error instanceof Error
          ? error.message
          : "Unable to upload the dataset. Please try again.",
      );
    } finally {
      setUploading(false);
    }
  };

  return (
    <main className="datasets-page">
      <header className="datasets-header">
        <Link to="/workspace" className="datasets-back-link">
          <ArrowLeft size={17} />
          <span>Back to workspace</span>
        </Link>

        <div className="datasets-header-brand">
          <Database size={18} />
          <span>MarketLens AI</span>
        </div>
      </header>

      <div className="datasets-content">
        <section className="datasets-intro">
          <div className="datasets-eyebrow">
            <Database size={15} />
            DATA MANAGEMENT
          </div>

          <h1>Bring your data into MarketLens AI.</h1>

          <p>
            Upload your datasets and let the platform inspect their structure,
            identify data types, and prepare them for analysis.
          </p>
        </section>

        <section className="datasets-upload-card">
          <div className="datasets-card-heading">
            <div className="datasets-heading-icon">
              <Upload size={20} />
            </div>

            <div>
              <h2>Upload a dataset</h2>
              <p>Start by selecting a CSV or Excel workbook.</p>
            </div>
          </div>

          <form onSubmit={handleUpload}>
            <label
              htmlFor="dataset-file"
              className={`datasets-dropzone ${isDragging ? "is-dragging" : ""} ${selectedFile ? "has-file" : ""}`}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
            >
              <input
                ref={fileInputRef}
                id="dataset-file"
                type="file"
                accept=".csv,.xlsx"
                className="datasets-file-input"
                onChange={handleFileChange}
                disabled={uploading}
              />

              <div className="datasets-upload-icon">
                {selectedFile ? (
                  <FileSpreadsheet size={27} />
                ) : (
                  <Upload size={27} />
                )}
              </div>

              {selectedFile ? (
                <>
                  <strong>{selectedFile.name}</strong>
                  <span>{formatBytes(selectedFile.size)}</span>
                  <span className="datasets-browse-text">
                    Choose a different file
                  </span>
                </>
              ) : (
                <>
                  <strong>Drop your file here</strong>
                  <span>or browse files from your computer</span>
                  <span className="datasets-browse-text">Browse files</span>
                </>
              )}
            </label>

            <div className="datasets-supported-formats">
              <span>CSV</span>
              <span>XLSX</span>
              <span>Maximum file size: 50 MB</span>
            </div>

            <div className="datasets-form-group">
              <label htmlFor="dataset-name">
                Dataset name <span>(optional)</span>
              </label>

              <input
                id="dataset-name"
                type="text"
                value={datasetName}
                onChange={(event) => setDatasetName(event.target.value)}
                placeholder="e.g. Online Retail Transactions"
                maxLength={200}
                disabled={uploading}
              />

              <small>
                Leave blank to use the original filename.
              </small>
            </div>

            {uploadError && (
              <div className="datasets-message datasets-error" role="alert">
                <AlertCircle size={18} />
                <span>{uploadError}</span>
              </div>
            )}

            {uploading && (
              <div className="datasets-message datasets-progress" role="status">
                <LoaderCircle size={18} className="datasets-spinner" />
                <span>
                  Uploading and profiling your dataset. This may take a
                  moment for larger files...
                </span>
              </div>
            )}

            <button
              type="submit"
              className="datasets-submit-button"
              disabled={!selectedFile || uploading}
            >
              {uploading ? (
                <>
                  <LoaderCircle size={18} className="datasets-spinner" />
                  Processing dataset...
                </>
              ) : (
                <>
                  <Upload size={17} />
                  Upload dataset
                </>
              )}
            </button>
          </form>
        </section>

        {uploadedDataset && (
          <section className="datasets-result">
            <div className="datasets-result-heading">
              <div className="datasets-success-icon">
                <CheckCircle2 size={22} />
              </div>

              <div>
                <h2>Dataset uploaded successfully</h2>
                <p>
                  Your file has been registered and its schema has been
                  profiled.
                </p>
              </div>
            </div>

            <div className="datasets-summary">
              <div className="datasets-summary-card">
                <span>Rows</span>
                <strong>
                  {uploadedDataset.row_count.toLocaleString()}
                </strong>
              </div>

              <div className="datasets-summary-card">
                <span>Columns</span>
                <strong>
                  {uploadedDataset.column_count.toLocaleString()}
                </strong>
              </div>

              <div className="datasets-summary-card">
                <span>File size</span>
                <strong>{formatBytes(uploadedDataset.file_size_bytes)}</strong>
              </div>

              <div className="datasets-summary-card">
                <span>Status</span>
                <strong className="datasets-ready-status">
                  {uploadedDataset.status}
                </strong>
              </div>
            </div>

            <div className="datasets-result-details">
              <div>
                <span>Dataset name</span>
                <strong>{uploadedDataset.name}</strong>
              </div>

              <div>
                <span>Original filename</span>
                <strong>{uploadedDataset.original_filename}</strong>
              </div>

              <div>
                <span>Uploaded</span>
                <strong>{formatDate(uploadedDataset.created_at)}</strong>
              </div>

              <div>
                <span>Format</span>
                <strong>{uploadedDataset.file_format.toUpperCase()}</strong>
              </div>
            </div>

            <div className="datasets-schema-heading">
              <div>
                <h3>Schema preview</h3>
                <p>
                  Detected column names, inferred types and basic profiling.
                </p>
              </div>

              <span>
                {uploadedDataset.columns.length} columns
              </span>
            </div>

            <div className="datasets-table-wrapper">
              <table className="datasets-schema-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Column name</th>
                    <th>Detected type</th>
                    <th>Null values</th>
                    <th>Distinct values</th>
                  </tr>
                </thead>

                <tbody>
                  {uploadedDataset.columns.map((column) => (
                    <tr key={column.normalized_name}>
                      <td>{column.ordinal_position}</td>
                      <td>
                        <strong>{column.column_name}</strong>
                        {column.normalized_name !== column.column_name && (
                          <small>{column.normalized_name}</small>
                        )}
                      </td>
                      <td>
                        <span className="datasets-type-badge">
                          {column.inferred_type}
                        </span>
                      </td>
                      <td>{column.null_count.toLocaleString()}</td>
                      <td>
                        {column.distinct_count === null
                          ? "Not calculated"
                          : column.distinct_count.toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="datasets-result-footer">
              <CheckCircle2 size={16} />
              Dataset registration and profiling completed.
            </div>
          </section>
        )}

        <footer className="datasets-page-footer">
          <span>MARKETLENS AI</span>
          <span>Private dataset storage</span>
        </footer>
      </div>
    </main>
  );
}
