<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="isOpen && backlogItem" class="modal-overlay" @click="close">
        <div class="modal-container" @click.stop>
          <div class="modal-header">
            <h3 class="modal-title">
              {{ mode === "view" ? "Purchase Order" : "Create Purchase Order" }}
            </h3>
            <button class="close-button" @click="close" aria-label="Close">
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                <path
                  d="M15 5L5 15M5 5L15 15"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                />
              </svg>
            </button>
          </div>

          <div class="modal-body">
            <div class="item-summary">
              <h4 class="item-name">
                {{ translateProductName(backlogItem.item_name) }}
              </h4>
              <div class="item-meta">
                SKU: {{ backlogItem.item_sku }} · Order
                {{ backlogItem.order_id }} · Shortage: {{ shortage }} units
              </div>
            </div>

            <div v-if="loading" class="state">Loading…</div>

            <!-- View mode: read-only details of the existing PO -->
            <div v-else-if="mode === 'view' && po" class="details">
              <div class="detail">
                <span class="label">PO Number</span
                ><span class="value">{{ po.id }}</span>
              </div>
              <div class="detail">
                <span class="label">Status</span
                ><span class="value">{{ po.status }}</span>
              </div>
              <div class="detail">
                <span class="label">Supplier</span
                ><span class="value">{{ po.supplier_name }}</span>
              </div>
              <div class="detail">
                <span class="label">Quantity</span
                ><span class="value">{{ po.quantity }}</span>
              </div>
              <div class="detail">
                <span class="label">Unit Cost</span
                ><span class="value">${{ po.unit_cost.toFixed(2) }}</span>
              </div>
              <div class="detail">
                <span class="label">Total</span
                ><span class="value"
                  >${{ (po.quantity * po.unit_cost).toFixed(2) }}</span
                >
              </div>
              <div class="detail">
                <span class="label">Created</span
                ><span class="value">{{ po.created_date }}</span>
              </div>
              <div class="detail">
                <span class="label">Expected Delivery</span
                ><span class="value">{{ po.expected_delivery_date }}</span>
              </div>
              <div v-if="po.notes" class="detail full">
                <span class="label">Notes</span
                ><span class="value">{{ po.notes }}</span>
              </div>
            </div>

            <!-- Create mode -->
            <form
              v-else-if="mode === 'create'"
              class="form"
              @submit.prevent="submit"
            >
              <label
                >Supplier
                <input v-model.trim="form.supplier_name" type="text" required />
              </label>
              <label
                >Quantity
                <input
                  v-model.number="form.quantity"
                  type="number"
                  min="1"
                  required
                />
              </label>
              <label
                >Unit Cost ($)
                <input
                  v-model.number="form.unit_cost"
                  type="number"
                  min="0"
                  step="0.01"
                  required
                />
              </label>
              <label
                >Expected Delivery
                <input
                  v-model="form.expected_delivery_date"
                  type="date"
                  required
                />
              </label>
              <label class="full"
                >Notes
                <textarea v-model="form.notes" rows="2"></textarea>
              </label>
              <div class="total">Total: ${{ total }}</div>
            </form>

            <div v-if="error" class="state error">{{ error }}</div>
          </div>

          <div class="modal-footer">
            <button class="btn-secondary" @click="close">Close</button>
            <button
              v-if="mode === 'create'"
              class="btn-primary"
              :disabled="saving"
              @click="submit"
            >
              {{ saving ? "Creating…" : "Create PO" }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script>
import { ref, computed, watch } from "vue";
import { api } from "../api";
import { useI18n } from "../composables/useI18n";

export default {
  name: "PurchaseOrderModal",
  props: {
    isOpen: { type: Boolean, required: true },
    backlogItem: { type: Object, default: null },
    mode: { type: String, default: "create" }, // 'create' | 'view'
  },
  emits: ["close", "po-created"],
  setup(props, { emit }) {
    const { translateProductName } = useI18n();
    const po = ref(null);
    const loading = ref(false);
    const saving = ref(false);
    const error = ref("");
    const form = ref({});

    const shortage = computed(() =>
      props.backlogItem
        ? props.backlogItem.quantity_needed -
          props.backlogItem.quantity_available
        : 0,
    );
    const total = computed(() =>
      ((form.value.quantity || 0) * (form.value.unit_cost || 0)).toFixed(2),
    );

    // Reset (create) or fetch (view) every time the modal opens, so a previous item's data never lingers
    watch(
      () => [props.isOpen, props.backlogItem, props.mode],
      async () => {
        if (!props.isOpen || !props.backlogItem) return;
        error.value = "";
        po.value = null;
        if (props.mode === "view") {
          loading.value = true;
          try {
            po.value = await api.getPurchaseOrderByBacklogItem(
              props.backlogItem.id,
            );
          } catch (e) {
            error.value = "Failed to load purchase order";
          } finally {
            loading.value = false;
          }
        } else {
          form.value = {
            supplier_name: "",
            quantity: shortage.value,
            unit_cost: 0,
            expected_delivery_date: "",
            notes: "",
          };
        }
      },
      { immediate: true },
    );

    const submit = async () => {
      error.value = "";
      const f = form.value;
      if (
        !f.supplier_name ||
        !(f.quantity > 0) ||
        f.unit_cost < 0 ||
        !f.expected_delivery_date
      ) {
        error.value = "Please fill in all required fields";
        return;
      }
      saving.value = true;
      try {
        const created = await api.createPurchaseOrder({
          backlog_item_id: props.backlogItem.id,
          supplier_name: f.supplier_name,
          quantity: f.quantity,
          unit_cost: f.unit_cost,
          expected_delivery_date: f.expected_delivery_date,
          notes: f.notes || null,
        });
        emit("po-created", created);
      } catch (e) {
        error.value =
          e.response?.data?.detail || "Failed to create purchase order";
      } finally {
        saving.value = false;
      }
    };

    const close = () => emit("close");

    return {
      po,
      loading,
      saving,
      error,
      form,
      shortage,
      total,
      submit,
      close,
      translateProductName,
    };
  },
};
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2000;
  padding: 1rem;
}
.modal-container {
  background: white;
  border-radius: 12px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.15);
  max-width: 600px;
  width: 100%;
  max-height: 90vh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1.5rem;
  border-bottom: 1px solid #e2e8f0;
}
.modal-title {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
}
.close-button {
  background: none;
  border: none;
  color: #64748b;
  cursor: pointer;
  padding: 0.5rem;
  border-radius: 6px;
  display: flex;
}
.close-button:hover {
  background: #f1f5f9;
  color: #0f172a;
}
.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 1.5rem;
}
.item-summary {
  padding-bottom: 1rem;
  margin-bottom: 1rem;
  border-bottom: 1px solid #e2e8f0;
}
.item-name {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
  margin: 0 0 0.25rem;
}
.item-meta {
  font-size: 0.875rem;
  color: #64748b;
}
.form,
.details {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 1rem;
}
.form label {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  font-size: 0.813rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
}
.form input,
.form textarea {
  padding: 0.5rem 0.75rem;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-size: 0.938rem;
  text-transform: none;
  letter-spacing: 0;
  font-weight: 400;
  color: #0f172a;
  font-family: inherit;
}
.full {
  grid-column: 1 / -1;
}
.total {
  grid-column: 1 / -1;
  font-weight: 700;
  color: #0f172a;
  text-align: right;
}
.detail {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
.label {
  font-size: 0.813rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
}
.value {
  font-size: 0.938rem;
  font-weight: 500;
  color: #0f172a;
}
.state {
  padding: 1rem 0;
  color: #64748b;
}
.state.error {
  color: #dc2626;
}
.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
  padding: 1rem 1.5rem;
  border-top: 1px solid #e2e8f0;
}
.btn-primary,
.btn-secondary {
  padding: 0.5rem 1.25rem;
  border-radius: 6px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
}
.btn-primary {
  background: #2563eb;
  color: white;
}
.btn-primary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.btn-secondary {
  background: white;
  color: #334155;
  border-color: #cbd5e1;
}
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.2s ease;
}
.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}
</style>
