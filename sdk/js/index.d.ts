export interface TrackResult {
  title: string;
  artist?: string;
  platform: string;
  duration?: number | string | null;
  url: string;
  stream_url?: string | null;
  media_type: "audio" | "video";
  thumbnail?: string | null;
}

export class ApiMusicBotClient {
  constructor(baseUrl?: string);
  health(): Promise<{ status: string; service: string; media: string[] }>;
  search(query: string, mediaType?: "audio" | "video"): Promise<TrackResult>;
}
