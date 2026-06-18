export interface User { id: number; email: string; created_at: string }
export interface ShortUrl {
  short_code: string; short_url: string; original_url: string; created_at: string;
  expires_at: string | null; is_active: boolean; click_count: number; is_custom_alias: boolean;
}
export interface UrlList { items: ShortUrl[]; total: number; limit: number; offset: number }
export interface ActivityPoint { bucket: string; clicks: number }
export interface ClickEvent { id: number; event_id: string; occurred_at: string; referrer: string | null; referrer_host: string | null; user_agent: string | null }
export interface BreakdownItem { name: string; clicks: number }
export interface AnalyticsData {
  total_clicks: number; activity: ActivityPoint[]; referrers: BreakdownItem[];
  user_agents: BreakdownItem[]; recent_events: ClickEvent[];
  url_performance: { short_code: string; original_url: string; clicks: number }[];
  url?: ShortUrl;
}
export interface Overview {
  total_urls: number; total_clicks: number; active_urls: number; clicks_today: number;
  activity: ActivityPoint[]; recent_urls: ShortUrl[]; top_urls: ShortUrl[];
}
export interface SystemStatus {
  status: 'healthy' | 'degraded'; instance: string; timestamp: string;
  services: { name: string; status: 'healthy' | 'degraded'; latency_ms: number }[];
}
export interface CreateUrlInput { original_url: string; custom_alias?: string; expires_at?: string }
