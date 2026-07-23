export type FieldConfidence = "high" | "medium" | "low";

export type LineItem = {
  description: string;
  quantity: number;
  unit_price: number;
  amount: number;
};

export type ExtractedData = {
  invoice_number: string | null;
  invoice_date: string | null;
  vendor_name: string | null;
  line_items: LineItem[];
  subtotal: number | null;
  tax: number | null;
  total: number | null;
  field_confidence: Record<string, FieldConfidence>;
  needs_review: boolean;
  review_reasons: string[];
};

export type ProcessStatus = "approved" | "needs_review" | "error";

export type ProcessRecord = {
  file: string;
  timestamp: string;
  status: ProcessStatus;
  vendor_name?: string | null;
  invoice_number?: string | null;
  total?: number | null;
  review_reasons?: string[];
  processed_path?: string;
  input_tokens?: number | null;
  output_tokens?: number | null;
  extracted_data?: ExtractedData;
  reason?: string;
};
