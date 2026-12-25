<script lang="ts">
  import QRCode from 'qrcode';
  let { value, size = 200 }: { value: string; size?: number } = $props();
  let svg = $state('');
  $effect(() => {
    const v = value;
    const w = size;
    let live = true;
    void QRCode.toString(v, { type: 'svg', errorCorrectionLevel: 'M', margin: 0, width: w }).then((s) => live && (svg = s));
    return () => (live = false);
  });
</script>

<!-- generated locally from our own result URL -->
<div class="leading-none" style:width="{size}px" style:height="{size}px">{@html svg}</div>
