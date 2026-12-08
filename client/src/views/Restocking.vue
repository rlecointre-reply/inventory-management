<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import { api } from "../api";
import { useI18n } from "../composables/useI18n";
import { formatCurrency } from "../utils/currency";

const { t, currentCurrency } = useI18n();

const BUDGET_MAX = 500000;
const BUDGET_STEP = 5000;
const DEBOUNCE_MS = 250;

const budget = ref(100000);
const items = ref([]);
const unaffordable = ref([]);
const totalCost = ref(0);
const remainingBudget = ref(0);
const loading = ref(true);
const error = ref(null);
const submitting = ref(false);
const orderError = ref(null);
const orderSuccess = ref(null);

// Amounts from the API are USD; formatCurrency converts to JPY when the locale is ja.
const money = (amount) => formatCurrency(amount, currentCurrency.value);

let debounceTimer = null;
// Monotonic request id: only the most recently issued request may update state, so
// responses arriving out of order during rapid slider dragging are discarded.
let requestSeq = 0;

const loadRecommendations = async () => {
  const seq = ++requestSeq;
  loading.value = true;
  error.value = null;
  try {
    const data = await api.getRestockRecommendations(budget.value);
    if (seq !== requestSeq) return; // stale response
    items.value = data.items;
    unaffordable.value = data.unaffordable || [];
    totalCost.value = data.total_cost;
    remainingBudget.value = data.remaining_budget;
    loading.value = false;
  } catch (err) {
    if (seq !== requestSeq) return;
    console.error("Restock recommendations error:", err);
    error.value = t("restocking.loadError");
    items.value = [];
    unaffordable.value = [];
    loading.value = false;
  }
};

// Debounced on slider input. loading is set immediately so the Place Order button
// cannot submit a list that no longer matches the slider position.
const onBudgetInput = () => {
  loading.value = true;
  orderSuccess.value = null;
  orderError.value = null;
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(loadRecommendations, DEBOUNCE_MS);
};

const canPlaceOrder = computed(
  () => items.value.length > 0 && !submitting.value && !loading.value,
);

const placeOrder = async () => {
  if (!canPlaceOrder.value) return;
  submitting.value = true;
  orderError.value = null;
  orderSuccess.value = null;
  try {
    const order = await api.createRestockOrder(
      items.value.map((i) => ({ sku: i.sku, quantity: i.quantity })),
    );
    orderSuccess.value = t("restocking.orderPlaced", {
      number: order.order_number,
      days: order.lead_time_days,
    });
    await loadRecommendations();
  } catch (err) {
    orderError.value = err.response?.data?.detail || t("restocking.orderError");
  } finally {
    submitting.value = false;
  }
};

onMounted(loadRecommendations);
onBeforeUnmount(() => {
  clearTimeout(debounceTimer);
  requestSeq++; // invalidate in-flight requests
});
</script>

<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t("restocking.title") }}</h2>
      <p>{{ t("restocking.description") }}</p>
    </div>

    <div class="card">
      <div class="budget-row">
        <label class="stat-label" for="budget-slider">{{
          t("restocking.budget")
        }}</label>
        <input
          id="budget-slider"
          v-model.number="budget"
          class="budget-slider"
          type="range"
          min="0"
          :max="BUDGET_MAX"
          :step="BUDGET_STEP"
          @input="onBudgetInput"
        />
        <div class="slider-scale">
          <span>{{ money(0) }}</span>
          <span>{{ money(BUDGET_MAX) }}</span>
        </div>
      </div>
      <div class="stats-grid summary-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t("restocking.budget") }}</div>
          <div class="stat-value">{{ money(budget) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t("restocking.totalCost") }}</div>
          <div class="stat-value">{{ money(totalCost) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t("restocking.remainingBudget") }}</div>
          <div class="stat-value">
            {{ money(Math.max(0, budget - totalCost)) }}
          </div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <h3 class="card-title">
          {{ t("restocking.recommendedItems") }} ({{ items.length }})
        </h3>
        <button
          class="place-order-btn"
          :disabled="!canPlaceOrder"
          @click="placeOrder"
        >
          {{
            submitting ? t("restocking.placing") : t("restocking.placeOrder")
          }}
        </button>
      </div>

      <div v-if="orderSuccess" class="notice success-notice">
        {{ orderSuccess }}
      </div>
      <div v-if="orderError" class="error">{{ orderError }}</div>

      <div v-if="loading && !items.length" class="loading">
        {{ t("common.loading") }}
      </div>
      <div v-else-if="error" class="error">{{ error }}</div>
      <div v-else-if="!items.length && !loading" class="loading">
        {{ t("restocking.empty") }}
      </div>
      <div v-else class="table-container" :class="{ dimmed: loading }">
        <table>
          <thead>
            <tr>
              <th>{{ t("restocking.table.item") }}</th>
              <th>{{ t("restocking.table.supplier") }}</th>
              <th>{{ t("restocking.table.trend") }}</th>
              <th class="num">{{ t("restocking.table.forecast") }}</th>
              <th class="num">{{ t("restocking.table.onHand") }}</th>
              <th class="num">{{ t("restocking.table.shortfall") }}</th>
              <th class="num">{{ t("restocking.table.quantity") }}</th>
              <th class="num">{{ t("restocking.table.unitCost") }}</th>
              <th class="num">{{ t("restocking.table.lineTotal") }}</th>
              <th class="num">{{ t("restocking.table.leadTime") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in items" :key="item.sku">
              <td>
                <strong>{{ item.item_name }}</strong>
                <div class="sku">{{ item.sku }}</div>
              </td>
              <td>{{ item.supplier }}</td>
              <td>
                <span :class="['badge', item.trend]">{{ item.trend }}</span>
              </td>
              <td class="num">{{ item.forecasted_demand.toLocaleString() }}</td>
              <td class="num">{{ item.quantity_on_hand.toLocaleString() }}</td>
              <td class="num">{{ item.shortfall.toLocaleString() }}</td>
              <td class="num">
                <strong>{{ item.quantity.toLocaleString() }}</strong>
              </td>
              <td class="num">{{ money(item.unit_cost) }}</td>
              <td class="num">
                <strong>{{ money(item.line_total) }}</strong>
              </td>
              <td class="num">{{ item.lead_time_days }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p v-if="unaffordable.length && !loading" class="unaffordable-note">
        {{ t("restocking.unaffordable", { skus: unaffordable.join(", ") }) }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.budget-row {
  margin-bottom: 1rem;
}

.budget-slider {
  width: 100%;
  accent-color: #2563eb;
  cursor: pointer;
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  font-size: 0.75rem;
  color: #64748b;
}

.summary-grid {
  margin-bottom: 0;
}

.place-order-btn {
  background: #2563eb;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 0.5rem 1.25rem;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: #1d4ed8;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  color: #64748b;
  cursor: not-allowed;
}

.notice {
  padding: 0.75rem 1rem;
  border-radius: 8px;
  margin-bottom: 1rem;
  font-size: 0.938rem;
}

.success-notice {
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  color: #065f46;
}

.num {
  text-align: right;
}

.sku {
  font-size: 0.75rem;
  color: #64748b;
}

.dimmed {
  opacity: 0.55;
  transition: opacity 0.15s ease;
}

.unaffordable-note {
  margin-top: 0.75rem;
  font-size: 0.813rem;
  color: #64748b;
}
</style>
