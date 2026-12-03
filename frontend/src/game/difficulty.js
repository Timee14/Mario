import { fetchRecommendedDifficulty } from '../api/client.js';

export const DIFFICULTY_PRESETS = {
  easy: {
    label: 'EASY',
    enemySpeed: 45,
    maxEnemies: 2,
    color: '#2ecc71',
  },
  normal: {
    label: 'NORMAL',
    enemySpeed: 65,
    maxEnemies: 4,
    color: '#f1c40f',
  },
  hard: {
    label: 'HARD',
    enemySpeed: 95,
    maxEnemies: 6,
    color: '#e74c3c',
  },
};

const HARD_EXTRA_ENEMIES = [
  { x: 800, y: 352 },
  { x: 1472, y: 352 },
];

/**
 * Return preset parameters for a given difficulty key.
 * @param {'easy'|'normal'|'hard'} difficulty
 */
export function getDifficultyConfig(difficulty) {
  return DIFFICULTY_PRESETS[difficulty] || DIFFICULTY_PRESETS.normal;
}

/**
 * Adjust the enemy spawn list according to difficulty level.
 * @param {Array<{x: number, y: number}>} baseEnemies
 * @param {'easy'|'normal'|'hard'} difficulty
 */
export function selectEnemiesForDifficulty(baseEnemies = [], difficulty = 'normal') {
  const cfg = getDifficultyConfig(difficulty);
  if (difficulty === 'easy') {
    return baseEnemies.slice(0, cfg.maxEnemies);
  }
  if (difficulty === 'hard') {
    return [...baseEnemies, ...HARD_EXTRA_ENEMIES].slice(0, cfg.maxEnemies);
  }
  return baseEnemies.slice(0, cfg.maxEnemies);
}

/**
 * Fetch adaptive difficulty recommendation from GET /ml/difficulty before starting a run.
 * Falls back safely to 'normal' for unauthenticated users or network errors.
 */
export async function fetchDifficultySetting() {
  const token = localStorage.getItem('token');
  if (!token) {
    return {
      difficulty: 'normal',
      skillLabel: 'Guest',
      isFallback: true,
      config: DIFFICULTY_PRESETS.normal,
    };
  }

  try {
    const rec = await fetchRecommendedDifficulty();
    const difficulty = DIFFICULTY_PRESETS[rec?.difficulty] ? rec.difficulty : 'normal';
    return {
      difficulty,
      skillLabel: rec?.skill_label || 'Unranked',
      isFallback: Boolean(rec?.is_fallback),
      config: getDifficultyConfig(difficulty),
    };
  } catch (err) {
    console.warn('[Difficulty] Failed to fetch ML recommendation, falling back to normal:', err?.message || err);
    return {
      difficulty: 'normal',
      skillLabel: 'Unranked',
      isFallback: true,
      config: DIFFICULTY_PRESETS.normal,
    };
  }
}
