const { ModuleFederationPlugin } = require('webpack').container;
const { publisher, name } = require('../extension.json');

module.exports = {
  entry: {},
  output: {
    clean: true,
    publicPath: `/api/v1/extensions/${publisher}/${name}/`,
    chunkFilename: '[name].[contenthash].js',
  },
  resolve: { extensions: ['.tsx', '.ts', '.js'] },
  // Superset 6.1 exposes its extension APIs through window.superset.
  externalsType: 'window',
  externals: { '@apache-superset/core': 'superset' },
  module: {
    rules: [
      { test: /\.tsx?$/, use: 'ts-loader', exclude: /node_modules/ },
      { test: /\.png$/, type: 'asset/inline' },
    ],
  },
  plugins: [
    new ModuleFederationPlugin({
      name: 'byteGenie_supersetGenie',
      filename: 'remoteEntry.[contenthash].js',
      exposes: { './index': './src/index.tsx' },
      shared: { react: { singleton: true, import: false, requiredVersion: false } },
    }),
  ],
};
