import React from 'react';

export type DifficultySummaryData = {
  available: number;
  cohort_attempts: number;
  coverage: number | null;
  mean_bounded: number | null;
  mean_raw: number | null;
  outside_training_range: number;
};

// This label describes the unrounded aggregate mean; individual categories come from the API.
export function aggregateRange(score: number): 'Low' | 'Moderate' | 'High' {
  return score < 3.5 ? 'Low' : score < 4.5 ? 'Moderate' : 'High';
}

export function formatAggregateScore(score: number): string {
  const rounded = Number(score.toFixed(2));
  if (aggregateRange(score) !== aggregateRange(rounded)) return score < 3.5 ? '<3.50' : '<4.50';
  return score.toFixed(2);
}

export function DifficultySummary({data, onExplore}: {data: DifficultySummaryData; onExplore?: () => void}) {
  const score = data.mean_bounded;
  const available = data.available > 0 && score !== null && Number.isFinite(score) && score >= 1 && score <= 7;
  const range = available ? aggregateRange(score) : null;
  const formatted = available ? formatAggregateScore(score) : null;
  const position = available ? (score - 1) / 6 * 100 : null;
  return <section className="difficulty-summary" aria-labelledby="difficulty-summary-heading">
    <div className="difficulty-summary-copy">
      <span className="eyebrow">EXPERIMENTAL ML ESTIMATE</span>
      <h2 id="difficulty-summary-heading">Mean predicted task difficulty</h2>
      {available ? <div className="difficulty-score-line"><strong className="difficulty-score">{formatted}<small> / 7</small></strong><span className={'difficulty-range range-'+range!.toLowerCase()}>{range} range</span></div> : <p className="difficulty-unavailable">No difficulty estimate available</p>}
      <p className="difficulty-denominator">{data.available} available predictions / {data.cohort_attempts} instrumented task attempts</p>
      <p>This descriptive range summarizes the mean bounded prediction of available instrumented task attempts. It is not a backend-assigned classification of the entire website.</p>
      {available && <p className="difficulty-extrapolation">{data.outside_training_range} of {data.available} predictions used at least one input outside the observed training range. Even in-range inputs do not establish validity on another website.</p>}
      <p className="difficulty-caveat">Prediction coverage: {data.coverage === null ? 'Unavailable' : `${(100*data.coverage).toFixed(1)}%`}. Coverage is not accuracy. Estimates are experimental, not observed ratings or probabilities.</p>
      {onExplore && <button className="text-link difficulty-explore" onClick={onExplore}>Explore difficulty details →</button>}
    </div>
    <div className="difficulty-scale-wrap">
      <div className="difficulty-scale-title">Descriptive mean range</div>
      <div className="difficulty-gauge" role="img" aria-label={available ? `Mean bounded score ${formatted} out of 7, ${range} range. Low below 3.5, Moderate from 3.5 to below 4.5, High from 4.5.` : 'Difficulty scale unavailable; no mean prediction.'}>
        <div className="difficulty-scale"><span/><span/><span/>{position !== null && <i className="difficulty-marker" style={{left:`${position}%`}} data-position={position}/>}</div>
        <div className="difficulty-ticks"><span>1</span><span>3.5</span><span>4.5</span><span>7</span></div>
      </div>
      <div className="difficulty-legend"><span>Low &lt; 3.5</span><span>Moderate 3.5–&lt; 4.5</span><span>High ≥ 4.5</span></div>
      <details className="difficulty-technical"><summary>Technical details</summary><p>Mean raw regression output: {data.mean_raw === null ? 'Unavailable' : data.mean_raw}.</p><p>Linear Regression is unrestricted and can predict below 1 or above 7. Individual predictions are bounded for display before their mean is calculated; raw predictions remain unchanged.</p></details>
    </div>
  </section>;
}

export function DifficultyDistribution({categories, available}: {categories: Record<string,{count:number;proportion:number|null}>; available: number}) {
  return <section className="analysis-panel difficulty-distribution"><h2>Predicted difficulty distribution</h2><p>Backend-assigned individual categories among {available} available predictions.</p>
    {(['Low','Moderate','High'] as const).map(level => {
      const entry = categories[level];
      const proportion = entry?.proportion;
      return <div className={'distribution-row distribution-'+level.toLowerCase()} key={level}>
        <span className="distribution-label">{level}</span><span className="distribution-track" aria-hidden="true"><i style={{width: `${proportion == null ? 0 : proportion*100}%`}}/></span>
        <strong>{entry?.count ?? 0} <small>({proportion == null ? 'Unavailable' : `${(proportion*100).toFixed(1)}%`})</small></strong>
      </div>;
    })}
  </section>;
}

export function AttemptPrediction({interpretation}: {interpretation?: {display_score:string;difficulty_level:string;was_bounded:boolean;raw_prediction:number}}) {
  if (!interpretation) return <p>Prediction details unavailable.</p>;
  return <div className="attempt-prediction"><span className="eyebrow">EXPERIMENTAL TASK ESTIMATE</span><h3>Predicted difficulty</h3>
    <p className="attempt-prediction-score"><strong>{interpretation.display_score} <small>/ 7</small></strong><span>{interpretation.difficulty_level}</span></p>
    <p>Backend-assigned category · display score {interpretation.display_score} / 7 {interpretation.was_bounded ? '(bounded for display)' : ''}</p>
    <details><summary>Raw model prediction</summary><p>Raw prediction: {interpretation.raw_prediction}</p></details>
  </div>;
}
