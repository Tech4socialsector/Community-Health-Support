<template>
  <!-- /:doctypeRoute/worklist: Clinical Evaluation's clinic worklist, Patient
  Registration's (eligible people) or Screening's (the consented patients) - one route, picked by the card. -->
  <ScreeningWorklist v-if="route.params.doctypeRoute === 'screening'" />
  <RegistrationWorklist v-else-if="route.params.doctypeRoute === 'main-screening-form'" />
  <ClinicalWorklist v-else />
</template>

<script setup>
import { useRoute } from 'vue-router'
import ClinicalWorklist from '@/pages/ClinicalWorklist.vue'
import RegistrationWorklist from '@/pages/RegistrationWorklist.vue'
import ScreeningWorklist from '@/pages/ScreeningWorklist.vue'

const route = useRoute()
</script>
