export type MarketSample = {
  symbol: string;
  price_inr: number;
  currency: string;
  as_of: string;
  source: string;
  synthetic: boolean;
  corporate_action_adjusted: boolean;
};

export type ResearchCitation = {
  id: string;
  title: string;
  source: string;
  as_of: string;
  mode: 'live' | 'sample';
  license?: string;
  untrusted_text: boolean;
};

export type DailyResearchReport = {
  report_date: string;
  publication_status: 'published';
  mode: 'live' | 'sample';
  data_as_of: string;
  latest_observation_date: string;
  history_window: {
    start: string;
    end: string;
    observations: number;
    frequency: 'monthly';
  };
  summary: string;
  metrics: {
    adjusted_close_points: number;
    rolling_return_1y_pct: number | null;
    rolling_return_5y_pct: number | null;
    maximum_drawdown_pct: number;
    annualized_volatility_pct: number | null;
    market_regime: string;
    five_year_sip_vs_lumpsum: {
      monthly_contribution_inr: number;
      months: number;
      invested_inr: number;
      sip_ending_value_inr: number;
      lump_sum_same_capital_ending_value_inr: number;
      assumptions: string;
    };
  };
  historical_context: {
    answer: string;
    passages: Array<{ excerpt: string; citation_id: string; untrusted_text: true }>;
  };
  sections: {
    today_lesson:
      | {
          status: 'available';
          title: string;
          excerpt: string;
          citation_id: string;
          untrusted_text: true;
          quiz: {
            question: string;
            options: string[];
            correct_option: number;
            citation_id: string;
          };
        }
      | { status: 'unavailable'; reason: string };
    recent_news_digest: {
      status: 'available' | 'unavailable';
      window_days: number;
      items: Array<{
        title: string;
        published_at: string;
        excerpt: string | null;
        citation_id: string;
        untrusted_text: true;
      }>;
      reason: string | null;
    };
    news_market_association: {
      status: 'available' | 'unavailable';
      method: string;
      matched_months: number;
      minimum_months: number;
      citation_ids: string[];
      limitation: string;
      reason?: string;
      coefficient?: number;
      association?: 'positive' | 'negative' | 'near-zero';
      sample_size?: number;
      window_start?: string;
      window_end?: string;
    };
  };
  citations: ResearchCitation[];
};

export type Account = {
  id: string;
  email: string;
  role: 'learner';
  privacy_notice_version: string;
  privacy_notice_accepted_at: string;
  created_at: string;
};

export type AuthResult = {
  account: Account;
  access_token: string;
  token_type: 'bearer';
  expires_at: string;
};

export type PrivacyNotice = {
  version: string;
  data_collected: string[];
  retention: string;
  account_deletion: string;
  shared_library: string;
  limitations: string;
};

export type LearningProgress = {
  topic: string;
  status: 'started' | 'completed';
  updated_at: string;
};

export type OfficialCurriculumUpdate = {
  id: string;
  authority: 'RBI' | 'SEBI' | 'NISM';
  title: string;
  source_url: string;
  published_at: string | null;
  listing_url: string;
  fetched_at: string;
};

export type OfficialCurriculumUpdateFeed = {
  updates: OfficialCurriculumUpdate[];
  synced_at: string | null;
  sources: Array<{ authority: 'RBI' | 'SEBI' | 'NISM'; synced_at: string | null; error: string | null }>;
  mode: 'live' | 'unavailable';
  source: string;
  content_notice: string;
};

export type BuildPortfolio = {
  id: string;
  name: string;
  description: string;
  allocations: Array<{ asset_class: string; weight_percent: number }>;
};

export type BuildPortfolioPlan = {
  portfolio_id: string;
  amount_inr: number;
  allocations: Array<{
    asset_class: string;
    weight_percent: number;
    target_amount_inr: number;
  }>;
  illustrative_only: true;
  source: string;
  as_of: string;
  mode: 'sample';
};

export type BuildIndicators = {
  symbol: string;
  sample_price_inr: number;
  sample_price_as_of: string;
  moving_average_12m: number;
  moving_average_36m: number;
  rolling_return_12m_percent: number | null;
  maximum_drawdown_percent: number;
  annualized_volatility_percent: number | null;
  points: Array<{ date: string; adjusted_close: number }>;
  source: string;
  as_of: string;
  mode: 'sample';
  synthetic: true;
  interpretation: string;
};

export type BuildScenario = {
  strategy: 'monthly' | 'lump_sum';
  invested_inr: number;
  ending_value_inr: number;
  change_inr: number;
  observations: number;
  start: string;
  end: string;
  series: Array<{ date: string; value_inr: number }>;
  source: string;
  as_of: string;
  mode: 'sample';
  synthetic: true;
  limitations: string;
};

export type PaperAccount = {
  cash_inr: number;
  virtual_balance_inr: number;
  holdings: Array<{
    symbol: 'DEMO';
    quantity: number;
    sample_price_inr: number;
    market_value_inr: number;
  }>;
  trades: Array<{
    id: number;
    side: 'buy' | 'sell';
    symbol: 'DEMO';
    quantity: number;
    price_inr: number;
    charge_inr: number;
    created_at: string;
  }>;
  initial_virtual_cash_inr: number;
  charge_assumption: string;
  symbol_source: string;
  as_of: string;
  mode: 'sample';
  real_money: false;
};

export type BuildChallenge = {
  id: string;
  title: string;
  description: string;
  completed: boolean;
};

export type BuildCalculation = {
  projected_value_inr?: number;
  required_monthly_amount_inr?: number;
  today_value_inr?: number;
  future_cost_inr?: number;
  estimated_corpus_inr?: number;
  estimated_tax_inr?: number;
  brokerage_inr?: number;
  exchange_inr?: number;
  stamp_inr?: number;
  transaction_tax_inr?: number;
  gst_inr?: number;
  total_inr?: number;
  method?: string;
  illustrative_only: true;
  source: string;
  as_of: string;
  mode: 'sample';
};

export type LearningPathway = {
  topic: string;
  lesson: {
    answer: string;
    confidence: 'low' | 'medium' | 'high';
    sources: Array<{
      title: string;
      source: string;
      as_of: string;
      mode: 'live' | 'sample';
      license?: string | null;
      page?: number | null;
      untrusted_text: boolean;
    }>;
    as_of: string | null;
    mode: 'live' | 'sample' | 'unavailable';
  };
  progress: LearningProgress | null;
  generation: string;
};

export let apiBase = (process.env.EXPO_PUBLIC_API_URL ?? '').replace(/\/+$/, '');

export function setApiBase(url: string): void {
  apiBase = url.trim().replace(/\/+$/, '');
}

export async function checkServer(): Promise<boolean> {
  if (!apiBase) return false;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 4000);
  try {
    const response = await fetch(`${apiBase}/health`, { signal: controller.signal });
    return response.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchDemoMarket(): Promise<MarketSample> {
  const response = await fetch(`${apiBase}/v1/market/demo`);
  if (!response.ok) throw new Error('Sample data is unavailable');
  const sample = (await response.json()) as MarketSample;
  if (!sample.source || !sample.as_of || sample.synthetic !== true) {
    throw new Error('Sample data failed provenance checks');
  }
  return sample;
}

export async function fetchDailyResearch(): Promise<DailyResearchReport | null> {
  const response = await fetch(`${apiBase}/v1/research/daily`);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error('Daily research is unavailable');
  const report = (await response.json()) as DailyResearchReport;
  if (
    report.publication_status !== 'published' ||
    !report.data_as_of ||
    !report.citations.length ||
    report.citations.some((citation) => !citation.source || !citation.as_of || !citation.mode)
  ) {
    throw new Error('Daily research failed publication provenance checks');
  }
  return report;
}

export async function fetchLearningFallback(): Promise<string> {
  const response = await fetch(`${apiBase}/v1/learn`);
  if (!response.ok) throw new Error('Learning service is unavailable');
  const result = (await response.json()) as { answer: string; confidence: string; sources: unknown[] };
  if (result.confidence !== 'low' && result.sources.length === 0) {
    throw new Error('Learning response is missing citations');
  }
  return result.answer;
}

export async function fetchPrivacyNotice(): Promise<PrivacyNotice> {
  const response = await fetch(`${apiBase}/v1/privacy/notice`);
  if (!response.ok) throw new Error('Privacy notice is unavailable');
  return (await response.json()) as PrivacyNotice;
}

export async function acceptPrivacyNotice(token: string, version: string): Promise<Account> {
  const response = await fetch(`${apiBase}/v1/auth/privacy-notice`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ privacy_notice_version: version, privacy_notice_accepted: true }),
  });
  if (!response.ok) throw new Error('Privacy notice acceptance failed');
  const result = (await response.json()) as { account: Account };
  return result.account;
}

export async function registerLearner(
  email: string,
  password: string,
  noticeVersion: string,
): Promise<AuthResult> {
  const response = await fetch(`${apiBase}/v1/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email,
      password,
      privacy_notice_version: noticeVersion,
      privacy_notice_accepted: true,
    }),
  });
  if (!response.ok) throw new Error('Account registration failed');
  return (await response.json()) as AuthResult;
}

export async function loginLearner(email: string, password: string): Promise<AuthResult> {
  const response = await fetch(`${apiBase}/v1/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) throw new Error('Sign-in failed');
  return (await response.json()) as AuthResult;
}

export async function fetchLearningPathway(
  token: string,
  topic: string,
  newsOnly = false,
): Promise<LearningPathway> {
  const query = new URLSearchParams({ topic, news_only: String(newsOnly) });
  const response = await fetch(`${apiBase}/v1/learn/pathway?${query.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error('Learning pathway is unavailable');
  return (await response.json()) as LearningPathway;
}

function isOfficialSourceUrl(value: unknown): value is string {
  if (typeof value !== 'string') return false;
  try {
    const url = new URL(value);
    return url.protocol === 'https:' &&
      ['www.rbi.org.in', 'www.sebi.gov.in', 'www.nism.ac.in'].includes(url.hostname);
  } catch {
    return false;
  }
}

function isOfficialCurriculumUpdate(value: unknown): value is OfficialCurriculumUpdate {
  if (typeof value !== 'object' || value === null) return false;
  if (
    !('id' in value) ||
    !('authority' in value) ||
    !('title' in value) ||
    !('source_url' in value) ||
    !('published_at' in value) ||
    !('listing_url' in value) ||
    !('fetched_at' in value)
  ) {
    return false;
  }
  return (
    typeof value.id === 'string' &&
    (value.authority === 'RBI' || value.authority === 'SEBI' || value.authority === 'NISM') &&
    typeof value.title === 'string' &&
    value.title.trim().length > 0 &&
    isOfficialSourceUrl(value.source_url) &&
    (typeof value.published_at === 'string' || value.published_at === null) &&
    isOfficialSourceUrl(value.listing_url) &&
    typeof value.fetched_at === 'string'
  );
}

function isCurriculumSourceStatus(
  value: unknown,
): value is OfficialCurriculumUpdateFeed['sources'][number] {
  if (typeof value !== 'object' || value === null) return false;
  if (!('authority' in value) || !('synced_at' in value) || !('error' in value)) return false;
  return (
    (value.authority === 'RBI' || value.authority === 'SEBI' || value.authority === 'NISM') &&
    (typeof value.synced_at === 'string' || value.synced_at === null) &&
    (typeof value.error === 'string' || value.error === null)
  );
}

export async function fetchOfficialCurriculumUpdates(limit = 40): Promise<OfficialCurriculumUpdateFeed> {
  const response = await fetch(`${apiBase}/v1/curriculum/updates?limit=${limit}`);
  if (!response.ok) throw new Error('Official curriculum updates are unavailable');
  const result = (await response.json()) as Partial<OfficialCurriculumUpdateFeed>;
  if (
    !Array.isArray(result.updates) ||
    !result.updates.every(isOfficialCurriculumUpdate) ||
    (result.mode !== 'live' && result.mode !== 'unavailable') ||
    !Array.isArray(result.sources) ||
    !result.sources.every(isCurriculumSourceStatus) ||
    (result.synced_at !== null && typeof result.synced_at !== 'string') ||
    typeof result.source !== 'string' ||
    typeof result.content_notice !== 'string'
  ) {
    throw new Error('Official curriculum updates failed provenance checks');
  }
  return {
    updates: result.updates,
    synced_at: result.synced_at,
    sources: result.sources,
    mode: result.mode,
    source: result.source,
    content_notice: result.content_notice,
  };
}

export async function fetchLearningProgress(token: string): Promise<LearningProgress[]> {
  const response = await fetch(`${apiBase}/v1/learn/progress`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error('Learning progress is unavailable');
  const result = (await response.json()) as { progress: LearningProgress[] };
  return result.progress;
}

export async function updateLearningProgress(
  token: string,
  topic: string,
  status: LearningProgress['status'],
): Promise<LearningProgress> {
  const response = await fetch(`${apiBase}/v1/learn/progress`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ topic, status }),
  });
  if (!response.ok) throw new Error('Progress update requires a cited lesson');
  const result = (await response.json()) as { progress: LearningProgress };
  return result.progress;
}

export async function exportLearnerData(token: string): Promise<Record<string, unknown>> {
  const response = await fetch(`${apiBase}/v1/auth/export`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error('Account export is unavailable');
  return (await response.json()) as Record<string, unknown>;
}

export async function logoutLearner(token: string): Promise<void> {
  const response = await fetch(`${apiBase}/v1/auth/logout`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error('Sign-out failed');
}

export async function deleteLearnerAccount(token: string, password: string): Promise<void> {
  const response = await fetch(`${apiBase}/v1/auth/me`, {
    method: 'DELETE',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ password }),
  });
  if (!response.ok) throw new Error('Account deletion failed');
}

async function postBuild<T>(path: string, payload: Record<string, unknown>): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error('Build request failed');
  return (await response.json()) as T;
}

export async function calculateSip(input: {
  monthly_amount: number;
  annual_rate_percent: number;
  months: number;
}): Promise<BuildCalculation> {
  return postBuild('/v1/calculator/sip', input);
}

export async function calculateBuildTool(
  tool: 'lump-sum' | 'goal' | 'inflation' | 'retirement' | 'charges' | 'tax',
  input: Record<string, unknown>,
): Promise<BuildCalculation> {
  return postBuild(`/v1/build/calculators/${tool}`, input);
}

export async function fetchBuildPortfolios(): Promise<BuildPortfolio[]> {
  const response = await fetch(`${apiBase}/v1/build/portfolios`);
  if (!response.ok) throw new Error('Starter portfolios are unavailable');
  const result = (await response.json()) as { portfolios: BuildPortfolio[]; mode: string; source: string; as_of: string };
  if (result.mode !== 'sample' || !result.source || !result.as_of) throw new Error('Portfolio provenance is unavailable');
  return result.portfolios;
}

export async function planBuildPortfolio(portfolioId: string, amount: number): Promise<BuildPortfolioPlan> {
  const result = await postBuild<BuildPortfolioPlan>('/v1/build/plan', {
    portfolio_id: portfolioId,
    amount,
  });
  if (result.mode !== 'sample' || !result.source || !result.as_of || !result.illustrative_only) {
    throw new Error('Portfolio plan provenance checks failed');
  }
  return result;
}

export async function fetchBuildIndicators(): Promise<BuildIndicators> {
  const response = await fetch(`${apiBase}/v1/build/watchlist`);
  if (!response.ok) throw new Error('Sample indicators are unavailable');
  const result = (await response.json()) as { items: BuildIndicators[] };
  const item = result.items[0];
  if (!item || item.synthetic !== true || item.mode !== 'sample' || !item.source || !item.as_of) {
    throw new Error('Indicator provenance checks failed');
  }
  return item;
}

export async function replayBuildScenario(input: {
  amount: number;
  start: string;
  end: string;
  strategy: 'monthly' | 'lump_sum';
}): Promise<BuildScenario> {
  const result = await postBuild<BuildScenario>('/v1/build/scenario', input);
  if (result.synthetic !== true || result.mode !== 'sample' || !result.source || !result.as_of) {
    throw new Error('Scenario provenance checks failed');
  }
  return result;
}

export async function fetchPaperAccount(token: string): Promise<PaperAccount> {
  const response = await fetch(`${apiBase}/v1/build/paper`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error('Paper account is unavailable');
  const result = (await response.json()) as PaperAccount;
  if (result.real_money !== false || result.mode !== 'sample' || !result.symbol_source) {
    throw new Error('Paper account provenance checks failed');
  }
  return result;
}

export async function submitPaperOrder(
  token: string,
  side: 'buy' | 'sell',
  quantity: number,
): Promise<PaperAccount> {
  const response = await fetch(`${apiBase}/v1/build/paper/orders`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ side, quantity }),
  });
  if (!response.ok) throw new Error('Paper order could not be completed');
  const result = (await response.json()) as PaperAccount;
  if (result.real_money !== false || result.mode !== 'sample') {
    throw new Error('Paper account provenance checks failed');
  }
  return result;
}

export async function fetchBuildChallenges(token: string): Promise<BuildChallenge[]> {
  const response = await fetch(`${apiBase}/v1/build/challenges`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error('Challenges are unavailable');
  const result = (await response.json()) as { challenges: BuildChallenge[]; mode: string; source: string; as_of: string };
  if (result.mode !== 'sample' || !result.source || !result.as_of) throw new Error('Challenge provenance is unavailable');
  return result.challenges;
}

export async function completeBuildChallenge(token: string, challengeId: string): Promise<BuildChallenge[]> {
  const response = await fetch(`${apiBase}/v1/build/challenges`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ challenge_id: challengeId }),
  });
  if (!response.ok) throw new Error('Challenge progress could not be saved');
  const result = (await response.json()) as { challenges: BuildChallenge[]; mode: string; source: string; as_of: string };
  if (result.mode !== 'sample' || !result.source || !result.as_of) throw new Error('Challenge provenance is unavailable');
  return result.challenges;
}

export async function fetchBuildWhy(topic: string): Promise<LearningPathway['lesson'] & { topic: string }> {
  const response = await fetch(`${apiBase}/v1/build/why?topic=${encodeURIComponent(topic)}`);
  if (!response.ok) throw new Error('Cited explanation is unavailable');
  return (await response.json()) as LearningPathway['lesson'] & { topic: string };
}