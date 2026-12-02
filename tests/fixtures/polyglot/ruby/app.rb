require_relative 'lib/report'
require 'yaml'

def load(params)
  data = YAML.load(params[:body])
  system("convert #{params[:file]}")
  token = rand(100000).to_s
  Digest::MD5.hexdigest(token)
end
