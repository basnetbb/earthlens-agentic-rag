export type HealthResponse = {
  service: string;
  version: string;
  environment: string;
  status: "healthy" | "degraded";
  checked_at: string;
  dependencies: Record<
    string,
    { status: "healthy" | "unavailable" | "disabled"; latency_ms?: number | null }
  >;
};

export type Citation = {
  number: number;
  source_id: string;
  chunk_id: string;
  title: string;
  url: string;
  section: string;
  page?: number | null;
};

export type ChatResponse = {
  answer: string;
  citations: Citation[];
  limitations: string[];
  conversation_id: string;
  response_id: string;
  retrieval_trace_id: string;
  abstained: boolean;
  answer_model: string;
  llm_invoked: boolean;
  generation_status: "not_invoked" | "succeeded" | "fallback";
  prompt_tokens: number;
  completion_tokens: number;
};

export type BBox = [number, number, number, number];

export type SceneCandidate = {
  item_id: string;
  platform: string;
  acquired_at: string;
  collection_id: string;
  cloud_cover: number | null;
  bbox: BBox;
  required_assets: {
    red: boolean;
    nir: boolean;
    qa_pixel: boolean;
    qa_radsat: boolean;
  };
  preview_url?: string | null;
};

export type SceneSearchResponse = {
  scenes: SceneCandidate[];
  returned: number;
  limitations: string[];
};

export type NdviResponse = {
  item_id: string;
  platform: string;
  acquired_at: string;
  bbox: BBox;
  statistics: {
    mean: number;
    median: number;
    standard_deviation: number;
    minimum: number;
    maximum: number;
    percentile_05: number;
    percentile_95: number;
  };
  valid_pixel_count: number;
  total_pixel_count: number;
  masked_pixel_fraction: number;
  processing_parameters: { exclude_water: boolean; exclude_cirrus: boolean };
  source_assets: Record<string, string>;
  png_artifact: string;
  provenance: {
    algorithm_version: string;
    collection_id: string;
    processing_crs: string;
    raster_shape: [number, number];
    reflectance_scale: number;
    reflectance_offset: number;
    qa_pixel_masked_bits: number[];
    qa_radsat_masked_bits: number[];
  };
  warnings: string[];
  limitations: string[];
};

export type DailyMetric = {
  day: string;
  responses: number;
  average_latency_ms: number;
  tokens: number;
};

export type CategoryMetric = { label: string; value: number };

export type MonitoringSummary = {
  generated_at: string;
  window_days: number;
  total_responses: number;
  average_latency_ms: number;
  total_tokens: number;
  feedback_count: number;
  positive_feedback_rate: number | null;
  daily: DailyMetric[];
  outcomes: CategoryMetric[];
  models: CategoryMetric[];
  retrieval_methods: CategoryMetric[];
  feedback: CategoryMetric[];
};
