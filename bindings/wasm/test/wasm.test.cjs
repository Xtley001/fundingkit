require("../../node/test/suite.cjs")(require("../pkg"));
require("../../node/test/core_math.cjs")(require("../pkg"));
require("../../node/test/venues.cjs")(require("../pkg"), { typedSamples: true });
require("../../node/test/margin.cjs")(require("../pkg"));
require("../../node/test/stats.cjs")(require("../pkg"));
require("../../node/test/backtest.cjs")(require("../pkg"));
require("../../node/test/pnl.cjs")(require("../pkg"));
require("../../node/test/carry.cjs")(require("../pkg"));
