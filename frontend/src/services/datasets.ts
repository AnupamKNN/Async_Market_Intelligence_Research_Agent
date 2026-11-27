import { apiRequest } from "./api";

export type DatasetFileFormat = "csv" | "xlsx";

export type DatasetInferredType =
  | "integer"
  | "number"
  | "boolean"
  | "date"
  | "datetime"
  | "string"
  | "unknown";

export interface DatasetColumn {
  ordinal_position: number;
  column_name: string;
  normalized_name: string;
  inferred_type: DatasetInferredType;
  null_count: number;
  distinct_count: number | null;
}

export interface DatasetUploadResponse {
  dataset_id: string;
  name: string;
  original_filename: string;
  file_format: DatasetFileFormat;
  mime_type: string;
  file_size_bytes: number;
  checksum_sha256: string;
  status: "ready";
  row_count: number;
  column_count: number;
  created_at: string;
  columns: DatasetColumn[];
}

export const datasetsApi = {
  upload: (
    file: File,
    name?: string,
  ): Promise<DatasetUploadResponse> => {
    const formData = new FormData();

    formData.append("file", file);

    if (name?.trim()) {
      formData.append("name", name.trim());
    }

    return apiRequest<DatasetUploadResponse>("/datasets", {
      method: "POST",
      body: formData,
    });
  },
};