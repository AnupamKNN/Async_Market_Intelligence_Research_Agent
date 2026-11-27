import { apiRequest } from "./api";

export interface ReferenceImageUploadResponse {
  image_id: string;
  original_filename: string;
  mime_type: "image/png" | "image/jpeg" | "image/webp";
  file_size_bytes: number;
  checksum_sha256: string;
  width: number;
  height: number;
  created_at: string;
}

export const referenceImagesApi = {
  upload: (file: File): Promise<ReferenceImageUploadResponse> => {
    const formData = new FormData();
    formData.append("file", file);

    return apiRequest<ReferenceImageUploadResponse>("/reference-images", {
      method: "POST",
      body: formData,
    });
  },
};
