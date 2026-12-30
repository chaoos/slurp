// The tree of an HDF5 file (web/h5tree.py, web/h5view.py): Quasar's tree, kept in the browser. It comes once, with the
// groups listed when it was made (the root, those on the way to the item shown, those expanded before a Reload); a
// group not listed yet is listed when it is first expanded ("load": the server lists that one group and sends its
// members, at most 5000, by "members"); the tree is never sent again whole. A click on an item says it ("pick", also
// for the item chosen already); the expanded groups go back as they change ("expanded").

export default {
  template: `
    <q-tree :nodes="tree" node-key="id" label-key="label" :selected="chosen" :expanded="open" selected-color="primary" dense
            no-transition @lazy-load="lazyLoad" @update:selected="picked" @update:expanded="expandedChanged">
      <template v-slot:default-header="scope">
        <span :class="scope.key === chosen ? 'bg-blue-1' : ''" style="border-radius: 3px; padding: 0 3px"><span
          v-for="p in scope.node.parts" :class="p.c" style="white-space: pre">{{ p.t }}</span></span>
      </template>
    </q-tree>`,
  props: {
    nodes: { type: Array, default: () => [] },
    expanded: { type: Array, default: () => [] },
    selected: { type: String, default: null },
  },
  data() {
    // (the browser's own copy: what comes later is added to it; the props are the tree as it was made)
    return { tree: JSON.parse(JSON.stringify(this.nodes)), open: [...this.expanded], chosen: this.selected };
  },
  mounted() {
    this.pending = {}; // key -> Quasar's {done, fail} of a group being listed
    this.seen = new ResizeObserver(() => {
      // (the item chosen in sight, once the tree is: a phone shows the item in its place, and it may come while another subtab is shown)
      if (this.$el.offsetParent === null) return;
      this.seen.disconnect();
      this.$el.querySelector(".q-tree__node--selected")?.scrollIntoView({ block: "nearest" });
    });
    this.seen.observe(this.$el);
  },
  unmounted() {
    this.seen?.disconnect();
  },
  methods: {
    lazyLoad({ key, done, fail }) {
      this.pending[key] = { done, fail };
      this.$emit("load", { key });
    },
    members(key, children) {
      const p = this.pending[key];
      delete this.pending[key];
      if (p) p.done(children);
    },
    failed(key) {
      const p = this.pending[key];
      delete this.pending[key];
      if (p) p.fail();
    },
    picked(key) {
      if (key === null) key = this.chosen; // (a click on the item chosen: it stays chosen, said again)
      this.chosen = key;
      if (key !== null) this.$emit("pick", { key });
    },
    expandedChanged(keys) {
      this.open = keys;
      this.$emit("expanded", { keys });
    },
  },
};
